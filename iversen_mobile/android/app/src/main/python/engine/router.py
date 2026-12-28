"""
Routeur : catalogue des solveurs + commande rapide en langage naturel.

La « commande rapide » comprend des formulations scolaires courantes :
    pgcd(252, 198)            ppcm de 12 et 18           factorise 360
    limite de (x^2-1)/(x-1) en 1          lim x->+oo (3x^2+x)/(x^2-5)
    dérivée de x^2 exp(x)     primitive de x e^x         intégrale de sin(x) de 0 à pi
    domaine de sqrt(x-1)/(x-2)             résoudre x^2-5x+6=0
    x^2-3x+2 < 0              x+y=5 ; x-y=1             convertir 255 en base 2
Tout ce qui n'est pas reconnu est signalé clairement (jamais deviné en silence).
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from .models import Correction
from .pro_common import REGISTRY, InputError, NotRecognized, normalize_text, run_solver

# Import des modules : leur chargement enregistre les solveurs dans REGISTRY.
from . import pro_algebra, pro_arith, pro_calculus, pro_expr, pro_geometry, pro_physics, pro_stats  # noqa: F401

SUBJECT_ORDER = ["Mathématiques", "Physique", "Chimie"]


def catalog() -> List[dict]:
    """Catalogue sérialisable pour l'interface (formulaires générés dynamiquement)."""
    out = []
    for s in REGISTRY.values():
        out.append({
            "id": s.id, "category": s.category, "subject": s.subject, "label": s.label, "levels": s.levels,
            "keywords": s.keywords,
            "fields": [{"name": f.name, "label": f.label, "default": f.default, "kind": f.kind,
                        "options": f.options, "hint": f.hint, "optional": f.optional} for f in s.fields],
            "examples": s.examples,
        })
    out.sort(key=lambda d: (SUBJECT_ORDER.index(d["subject"]) if d["subject"] in SUBJECT_ORDER else 9, d["category"], d["label"]))
    return out


_REL = re.compile(r"<=|>=|<|>")


def classify(text: str) -> Tuple[str, Dict[str, str]]:
    """Retourne (solver_id, params) ou lève InputError."""
    raw = text.strip()
    if not raw:
        raise InputError("Saisissez un exercice ou une commande.")
    t = normalize_text(raw)
    low = raw.lower().replace("é", "e").replace("è", "e").replace("ê", "e")

    # --- arithmétique ---
    m = re.search(r"(pgcd|ppcm)\s*(?:\(|de\s+)?\s*(-?\d+)\s*(?:[,;]|et)\s*(-?\d+)", low)
    if m:
        return "pgcd_ppcm", {"a": m.group(2), "b": m.group(3)}
    m = re.search(r"(?:factori[sz]e|decompos\w*|premier|diviseurs?)\D*(\d+)", low)
    if m and "x" not in low:
        return "factorisation", {"n": m.group(1)}
    m = re.search(r"convert\w*\s+([0-9a-zA-Z]+)\s+(?:de\s+la\s+base\s+(\d+)\s+)?(?:en|vers|->)\s*(?:base\s+)?(\d+|binaire|hexa\w*|octal)", low)
    if m:
        to = {"binaire": "2", "octal": "8"}.get(m.group(3), "16" if m.group(3).startswith("hexa") else m.group(3))
        return "base_conversion", {"value": m.group(1), "from_base": m.group(2) or "10", "to_base": to}
    m = re.search(r"(?:division euclidienne|reste)\D*(\d+)\D+(\d+)", low)
    if m:
        return "div_euclid", {"a": m.group(1), "b": m.group(2)}
    m = re.search(r"bezout\D*(-?\d+)\D+(-?\d+)", low)
    if m:
        return "bezout", {"a": m.group(1), "b": m.group(2)}

    # --- analyse ---
    if re.match(r"\s*(?:calcul\w*\s+)?(?:la\s+)?lim", low):
        mm = re.match(r"\s*(?:calcul\w*\s+)?(?:la\s+)?lim(?:ite)?\s*(?:de\s+)?(.*)$", raw, re.I)
        body = mm.group(1) if mm else raw
        a = None
        m2 = re.match(r"\s*x\s*(?:->|→|tend\s+vers|vers)\s*(\S+)\s+(.*)$", body)
        if m2:
            a, body = m2.group(1), m2.group(2)
        else:
            m3 = re.match(r"(.*?)\s+(?:en|quand\s+x\s*(?:->|→|tend\s+vers)|x\s*(?:->|→))\s*(\S+)\s*$", body)
            if m3:
                body, a = m3.group(1), m3.group(2)
        if a is None:
            raise InputError("Précisez le point : « limite de f(x) en a » (a peut être +oo ou -oo).")
        return "limit", {"f": body.strip(), "a": a, "side": "les deux"}
    m = re.match(r"\s*(?:calcul\w*\s+)?(?:la\s+)?d[eé]riv\w*\s*(?:de\s+)?(.+)$", raw, re.I)
    if m:
        return "derivative", {"f": re.sub(r"^f\(x\)\s*=\s*", "", m.group(1).strip()), "at": ""}
    m = re.match(r"\s*(?:calcul\w*\s+)?(?:une\s+|la\s+)?primitive\s*(?:de\s+)?(.+)$", raw, re.I)
    if m:
        return "primitive_integral", {"f": m.group(1).strip(), "a": "", "b": ""}
    m = re.match(r"\s*(?:calcul\w*\s+)?(?:l[’']?\s*)?int[eé]grale?\s*(?:de\s+)?(.+?)\s+de\s+(\S+)\s+(?:a|à)\s+(\S+)\s*$", raw, re.I)
    if m:
        return "primitive_integral", {"f": m.group(1).strip(), "a": m.group(2), "b": m.group(3)}
    m = re.match(r"\s*(?:ensemble de d[eé]finition|domaine|df)\s*(?:de|d')?\s*(?:f\(x\)\s*=\s*)?(.+)$", raw, re.I)
    if m:
        return "domain", {"f": m.group(1).strip()}
    if re.match(r"\s*y\s*['’′]", raw) or "y'" in raw or "y′" in raw:
        return "ode", {"eq": raw, "ic": ""}

    m = re.match(r"\s*(?:[eé]tud\w*|variations?)\s*(?:de\s+)?(?:la\s+)?(?:fonction\s+)?(?:f\s*\(\s*x\s*\)\s*=\s*)?(.+)$", raw, re.I)
    if m and "=" not in m.group(1) and not _REL.search(m.group(1)):
        return "function_study", {"f": m.group(1).strip()}
    m = re.match(r"\s*[fgh]\s*\(\s*x\s*\)\s*=\s*([^=<>]+)$", raw)
    if m:
        return "function_study", {"f": m.group(1).strip()}

    # --- chimie ---
    if "->" in raw or "→" in raw:
        raise InputError("CHIMIE")

    # --- systèmes / équations / inéquations ---
    parts = [p for p in re.split(r"[;\n]+", raw) if p.strip()]
    if len(parts) >= 2 and all("=" in normalize_text(p) and not _REL.search(normalize_text(p)) for p in parts):
        return "system", {"eqs": "\n".join(parts)}
    if len(parts) >= 2 and all(_REL.search(normalize_text(p)) for p in parts):
        return "ineq_system", {"ineqs": "\n".join(parts)}
    body = re.sub(r"^\s*(?:r[eé]soudre|resous|resoudre|r[eé]solution)\s*(?:dans\s*[ℝR]\s*)?(?:l[’']?\s*(?:[eé]quation|in[eé]quation)\s*)?:?\s*", "", raw, flags=re.I)
    nb = normalize_text(body)
    if _REL.search(nb):
        return "inequality", {"ineq": body}
    if "=" in nb:
        return "equation", {"eq": body, "domain": "ℝ"}
    # suite de nombres -> statistiques
    if re.fullmatch(r"[\d\s;.,\-]+", raw) and len(re.findall(r"\d", raw)) >= 3 and (";" in raw or " " in raw.strip()):
        return "descriptive", {"values": raw, "freq": ""}
    raise InputError("Commande non reconnue. Choisissez un type d'exercice dans le catalogue ci-dessous, ou reformulez (ex. « résoudre x^2-5x+6=0 »).")


def classify_full(text: str) -> Tuple[str, Dict[str, str]]:
    """Énoncé rédigé (« Calculer la dérivée de f(x)=… ») OU formule nue (« x^2-5x+6=0 ») -> (solveur, paramètres)."""
    from .understand import understand
    try:
        return understand(text)
    except InputError as e:
        if str(e) != "NON_RECONNU":
            raise
    try:
        sid, params = classify(text)       # formules nues : ancien routeur
    except InputError as e:
        if str(e).startswith("Commande non reconnue"):
            raise InputError("NON_RECONNU") from e
        raise
    return sid, params


NOT_RECOGNIZED_MSG = ("Énoncé non reconnu. Écrivez la formule (ex. « résoudre x^2-5x+6=0 », « dérivée de x^2*exp(x) »), "
                      "choisissez le type d'exercice dans le catalogue, ou utilisez l'assistant en ligne pour un énoncé rédigé.")


def quick_solve(text: str) -> Tuple[str, Correction]:
    try:
        sid, params = classify_full(text)
    except InputError as e:
        if str(e) in ("NON_RECONNU", "CHIMIE"):
            raise NotRecognized(NOT_RECOGNIZED_MSG) from e
        raise
    if sid == "chemistry_balance":
        from . import balance_equation, write_chemistry_correction
        eq = params["equation"]
        return sid, write_chemistry_correction("Équilibrage d'équation chimique", eq, balance_equation(eq))
    return sid, run_solver(sid, params)


def classify_ocr_line(text: str) -> Optional[dict]:
    """Propose, pour une ligne lue par l'OCR, le type d'exercice le plus probable."""
    try:
        sid, params = classify_full(text)
        label = "Équation chimique" if sid == "chemistry_balance" else REGISTRY[sid].label
        return {"solver_id": sid, "params": params, "label": label}
    except InputError as e:
        if str(e) == "CHIMIE":
            return {"solver_id": "chemistry_balance", "params": {"equation": text}, "label": "Équation chimique"}
        return None
