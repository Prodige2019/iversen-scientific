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
from . import intents, smart_input
from .pro_common import REGISTRY, InputError, NotRecognized, normalize_text, run_solver

# Import des modules : leur chargement enregistre les solveurs dans REGISTRY.
from . import pro_algebra, pro_arith, pro_calculus, pro_expr, pro_general, pro_geometry, pro_phys_text, pro_physics, pro_stats  # noqa: F401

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


class Unrecognized(InputError):
    """Énoncé non reconnu : porte des suggestions cliquables (type d'exercice + champs pré-remplis)."""

    def __init__(self, msg: str, suggestions=None):
        super().__init__(msg)
        self.suggestions = suggestions or []

    def __reduce__(self):  # picklable entre processus (run_isolated)
        return (Unrecognized, (str(self), self.suggestions))


_EXPR_SUGGEST = [("function_study", "f"), ("simplify_expr", "expr"), ("factor_expr", "expr"), ("expand_expr", "expr"),
                 ("derivative", "f"), ("domain", "f"), ("primitive_integral", "f"), ("limit", "f")]


def suggest_solvers(text: str, k: int = 5) -> list:
    """Propose les types d'exercices les plus plausibles pour un texte non reconnu."""
    t = intents.ascii_lower(text)
    out, seen = [], set()

    def push(sid, params):
        if sid in REGISTRY and sid not in seen:
            seen.add(sid)
            out.append({"solver_id": sid, "label": REGISTRY[sid].label, "params": params})

    cleaned = text.strip()
    if cleaned and intents.has_variable(cleaned) and "=" not in cleaned and not re.search(r"[<>≤≥]", cleaned) and re.fullmatch(r"[\w\s+\-*/^().,²³√π|]+", cleaned):
        for sid, field in _EXPR_SUGGEST:
            if sid in REGISTRY:
                first = REGISTRY[sid].fields[0].name
                push(sid, {first: cleaned})
    if re.search(r"\d\s*(?:m/s|kg|N\b|J\b|W\b|V\b|ohm|Ω|mol|°C|K\b|Pa|Hz)", text):
        for sid in ("newton2", "energy", "ohm_power", "projectile", "ideal_gas"):
            push(sid, {})
    words = set(re.findall(r"[a-z]{4,}", t))
    scored = []
    for sid, sv in REGISTRY.items():
        blob = intents.ascii_lower(" ".join(sv.keywords) + " " + sv.label)
        score = sum(1 for w in words if w in blob)
        if score:
            scored.append((score, sid))
    for _, sid in sorted(scored, reverse=True)[:k]:
        push(sid, {})
    return out[:k]


def _classify_legacy(text: str) -> Tuple[str, Dict[str, str]]:
    """Ancien classifieur (règles historiques). Retourne (solver_id, params) ou lève InputError."""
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
        eq = re.sub(r"^\s*(?:r[eé]soudre|r[eé]solution\s+de|r[eé]solvez|r[eé]sous)\s*(?:l['’]\s*)?(?:[eé]quation\s*)?(?:diff[eé]rentielle\s*)?:?\s*", "", raw, flags=re.I)
        ic = ""
        mi = re.search(r"(?:avec|[,;]|\bet\b)\s*(y\s*\(\s*[-\d.]+\s*\)\s*=\s*[-\d./]+(?:\s*[,;]\s*y\s*['’′]\s*\(\s*[-\d.]+\s*\)\s*=\s*[-\d./]+)*)\s*$", eq)
        if mi:
            ic, eq = mi.group(1), eq[:mi.start()].strip()
        return "ode", {"eq": eq, "ic": ic}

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
    raise Unrecognized("Commande non reconnue. Choisissez un type d'exercice proposé, ou reformulez (ex. « résoudre x^2-5x+6=0 »).", suggest_solvers(raw))


def classify(text: str) -> Tuple[str, Dict[str, str]]:
    """Retourne (solver_id, params) ou lève InputError.

    Pipeline : nettoyage de saisie (LaTeX, crochets, sin²x) → numérotation/consigne retirées →
    restriction d'intervalle (« sur [0 ; 2π] ») → nouvelles intentions → ancien routeur.
    """
    raw0 = (text or "").strip()
    if not raw0:
        raise InputError("Saisissez un exercice ou une commande.")
    raw = _rename_unknown(_reshape(smart_input.strip_numbering(smart_input.prepare(raw0))))
    raw, interval = smart_input.split_interval(raw)
    in_complex = False
    md = re.search(r"\s*[,;]?\s*(?:dans|sur|in)\s*(ℂ|C|ℝ|R)\b\s*\.?\s*$", raw)
    if md:
        in_complex = md.group(1) in ("ℂ", "C")
        raw = raw[:md.start()].strip()
    if in_complex and re.search(r"(?<![A-Za-z])z(?![A-Za-z])", raw) and not re.search(r"(?<![A-Za-z])x(?![A-Za-z])", raw):
        raw = re.sub(r"(?<![A-Za-z])z(?![A-Za-z])", "x", raw)       # résoudre z²+2z+5=0 dans ℂ
    found = intents.classify_new(raw)
    if found is None:
        found = _classify_legacy(raw)
    sid, params = found
    if in_complex and sid == "equation":
        params = dict(params)
        params["domain"] = "ℂ"
    if interval and sid in ("equation", "inequality"):
        params = dict(params)
        params["interval"] = interval
    return sid, params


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


_VERBS = r"calculer|déterminer|determiner|dériver|deriver|résoudre|resoudre|simplifier|développer|developper|factoriser|étudier|etudier|trouver|montrer|intégrer"
_TRAIL = {"dérivée": "Dériver", "dérivé": "Dériver", "derivee": "Dériver", "simplifier": "Simplifier", "simplification": "Simplifier",
          "développer": "Développer", "développement": "Développer", "factoriser": "Factoriser", "factorisation": "Factoriser",
          "primitive": "Primitive de", "calculer": "Calculer", "résoudre": "Résoudre", "resoudre": "Résoudre"}


def _reshape(raw: str) -> str:
    """Formes de saisie courantes : « x∈ℝ, … », « … dérivée », « définition ; calculer … »."""
    raw = re.sub(r"^\s*[a-z]\s*∈\s*ℝ\s*[,:;]\s*", "", raw)
    m = re.match(r"^(.*\S)\s+(" + "|".join(_TRAIL) + r")\s*[.?!]?\s*$", raw, re.I)
    if m and not re.match(r"^\s*(?:" + _VERBS + r"|soit|d[ée]riv|primitive)", m.group(1), re.I):
        raw = f"{_TRAIL[m.group(2).lower()]} {m.group(1)}"
    raw = re.sub(r"\s*[;,]\s*(?=(?:" + _VERBS + r")\b)", ". ", raw, flags=re.I)
    if re.match(r"^\s*[a-zA-Z]\w*\s*(?:\([^)]*\))?\s*=[^.]*\.\s+(?:" + _VERBS + r")\b", raw, re.I) and not re.match(r"^\s*soit\b", raw, re.I):
        raw = "Soit " + raw
    md = re.match(r"^\s*(?:soit\s+)?([a-zA-Z])\s*\(\s*x\s*\)\s*=\s*([^.;]+?)\s*[.;]\s+((?:" + _VERBS + r").+)$", raw, re.I)
    if md:
        from . import intake
        return intake.expand_context(md.group(3), {md.group(1): md.group(2)})
    ms = re.match(r"^\s*(?:soit\s+)?([a-zA-Z])_?\(?n\)?\s*=\s*([^.;]+?)\s*[.;]\s+(?:" + _VERBS + r")\s+\1_?\(?(\d+)\)?\s*$", raw, re.I)
    if ms:
        return "Calculer " + re.sub(r"(?<![A-Za-z])n(?![A-Za-z])", "(" + ms.group(3) + ")", ms.group(2))
    return raw


def _rename_unknown(raw: str) -> str:
    """Équation/inéquation en t, y, a… (une seule lettre inconnue autre que x) : on la renomme x, sinon le moteur
    traite la lettre comme un paramètre et répond « aucune solution » (réponse fausse et silencieuse)."""
    if not re.search(r"[=<>≤≥]", raw) or re.search(r"[a-zA-Z]\s*\(\s*[a-z]\s*\)\s*=|[a-zA-Z]_|\b[uvw]\s*\(\s*n", raw):
        return raw
    if re.search(r"(?<![A-Za-z])i(?![A-Za-z])|\di(?![A-Za-z])|module|argument|conjugu", raw, re.I):
        return raw
    if re.search(r"[A-Za-z]\s*['′’\"]|d[a-z]/d[a-z]|→|->|[A-Z][a-z]?\d|\+\s*[A-Z]|[A-Z]\s*\+", raw):
        return raw                                              # équation différentielle, réaction chimique
    body = re.sub(r"[A-Za-zÀ-ÿ]{2,}", " ", raw)                # mots et noms de fonctions
    letters = set(re.findall(r"(?<![A-Za-z])[a-df-hj-y](?![A-Za-z])", body))
    if "x" in letters or "X" in letters or len(letters) != 1:
        return raw
    v = letters.pop()
    out = re.sub(rf"(?<![A-Za-z]){v}(?![A-Za-z])", "x", raw)
    return out


def _prepare_head(text: str):
    """Nettoyage de saisie commun à toutes les routes : LaTeX/crochets/sin²x, numérotation, « sur [a ; b] », « dans ℂ »."""
    raw0 = (text or "").strip()
    if not raw0:
        raise InputError("Saisissez un exercice ou une commande.")
    raw = _rename_unknown(_reshape(smart_input.strip_numbering(smart_input.prepare(raw0))))
    raw, interval = smart_input.split_interval(raw)
    in_complex = False
    md = re.search(r"\s*[,;]?\s*(?:dans|sur|in)\s*(ℂ|C|ℝ|R)\b\s*\.?\s*$", raw)
    if md:
        in_complex = md.group(1) in ("ℂ", "C")
        raw = raw[:md.start()].strip()
    if in_complex and re.search(r"(?<![A-Za-z])z(?![A-Za-z])", raw) and not re.search(r"(?<![A-Za-z])x(?![A-Za-z])", raw):
        raw = re.sub(r"(?<![A-Za-z])z(?![A-Za-z])", "x", raw)
    return raw0, raw, interval, in_complex


def _post(sid, params, interval, in_complex):
    params = dict(params)
    if in_complex and sid == "equation":
        params["domain"] = "ℂ"
    if interval and sid in ("equation", "inequality"):
        params["interval"] = interval
    return sid, params


def _routes(text: str):
    """Générateur de (solveur, paramètres) candidats, du plus spécifique au plus général. Chaque candidat est ESSAYÉ :
    le premier qui aboutit est utilisé (un solveur qui refuse l'énoncé n'empêche donc plus les autres routes)."""
    raw0, raw, interval, in_complex = _prepare_head(text)
    seen = set()

    def emit(fn, arg):
        try:
            r = fn(arg)
        except InputError as e:
            return ("ERR", e)
        if r is None:
            return None
        sid, params = r
        key = (sid, tuple(sorted((k, str(v)) for k, v in params.items())))
        if key in seen:
            return None
        seen.add(key)
        return ("OK", _post(sid, params, interval, in_complex))

    stripped = _rename_unknown(smart_input.strip_numbering(raw0))
    order = [(classify_full, stripped), (intents.classify_new, raw), (classify_full, raw), (_classify_legacy, raw)]
    if "simplifi" in intents.ascii_lower(raw) and intents.has_variable(raw):
        order.insert(0, (intents.classify_new, raw))      # simplification avec domaine (ln x + ln x² − 3 ln x = 0 sur ]0 ; +∞[)
    for fn, arg in order:
        r = emit(fn, arg)
        if r is not None:
            yield r


def quick_solve(text: str) -> Tuple[str, Correction]:
    if re.search(r"(?<![A-Za-z])[fgh]\s*\(\s*[^()=]*\)", text or "") and "=" not in text:
        raise NotRecognized("La fonction n'est pas définie dans cette question : ajoutez sa définition (« Soit f(x) = … »).")
    first_err: Optional[Exception] = None
    chem = False
    solved_any_route = False
    for kind, val in _routes(text):
        if kind == "ERR":
            if str(val) in ("NON_RECONNU", "CHIMIE") or str(val).startswith("Commande non reconnue"):
                chem = chem or str(val) == "CHIMIE"
                first_err = first_err or val
                continue
            first_err = first_err if (first_err is not None and str(first_err) not in ("NON_RECONNU", "CHIMIE")) else val
            continue
        sid, params = val
        solved_any_route = True
        try:
            if sid == "chemistry_balance":
                from . import balance_equation, write_chemistry_correction
                eq = params["equation"]
                return sid, write_chemistry_correction("Équilibrage d'équation chimique", eq, balance_equation(eq))
            return sid, run_solver(sid, params)
        except InputError as e:
            first_err = first_err if (first_err is not None and str(first_err) not in ("NON_RECONNU", "CHIMIE")) else e
    if first_err is None or str(first_err) in ("NON_RECONNU", "CHIMIE") or isinstance(first_err, Unrecognized):
        raise NotRecognized(NOT_RECOGNIZED_MSG) if not isinstance(first_err, Unrecognized) else first_err
    raise first_err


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
