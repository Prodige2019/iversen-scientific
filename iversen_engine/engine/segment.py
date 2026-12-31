"""
Découpage d'une feuille d'exercices en exercices et questions.

Entrée : le texte d'une page (OCR, PDF, Word…) sous forme de lignes. Sortie : des exercices, chacun avec ses
questions. Trois difficultés réelles sont traitées :
  1. lignes coupées par la mise en page (« Résoudre dans ℝ : » / « x²−5x+6=0 ») -> recollées ;
  2. consigne commune (« Résoudre dans ℝ les équations suivantes : a) … b) … ») -> HÉRITÉE par chaque question ;
  3. en-têtes (« Exercice 2 », « Partie B ») -> nouveaux groupes.
Une ligne sans formule est conservée comme `prose` : jamais « corrigée » au hasard.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

from .ocr_fix import fix_ocr_lines, suspicious_exponent
from .pro_common import InputError
from .understand import clean_statement, fold

_HEADER = re.compile(r"^\s*(?:exercice|exo|probleme|partie|activite|question)\s*\.?\s*(\d+|[A-Z])\b\s*[:.)\-–—]*\s*(.*)$", re.I)
_MARKER = re.compile(r"^\s*(?:\(?\d{1,2}\s*[).]|\(?[a-hA-H]\s*[).]|\(?[ivxIVX]{1,4}\s*[).]|[-•*▪●○➢►]|Q\s*\d+\s*[:.)])\s+")
_DIRECTIVE = re.compile(r"\b(calculer|determiner|resoudre|resous|etudier|deriver|factoriser|developper|simplifier|donner|trouver|montrer|demontrer|"
                        r"ecrire|convertir|decomposer|equilibrer|dresser|effectuer|verifier|exprimer|deduire|tracer|justifier|comparer)\b")
_CONNECTOR_END = re.compile(r"\b(?:de|du|des|la|le|les|l'|d'|et|ou|a|en|si|que|par|avec|sur|dans|pour|au|aux|un|une)\s*$")
_OPEN_END = re.compile(r"[+\-−×*/=<>(\[{,;:^√]\s*$")
_CONT_START = re.compile(r"^\s*(?:[=+\-−×*/)\]}^<>≤≥]|et\b|ou\b|puis\b|avec\b|sur\b|pour\b|quand\b|lorsque\b|donc\b)", re.I)
_JUNK = re.compile(r"^\s*(?:page\s*\d+(?:\s*/\s*\d+)?|\d{1,3}|[-–—_=.\s]{3,}|\d+\s*/\s*\d+)\s*$", re.I)


def _unbalanced(s: str) -> bool:
    return s.count("(") > s.count(")") or s.count("[") > s.count("]") or s.count("{") > s.count("}")


def _is_incomplete(prev: str) -> bool:
    f = fold(prev)
    return bool(_OPEN_END.search(prev) or _unbalanced(prev) or _CONNECTOR_END.search(f))


def has_directive(text: str) -> bool:
    return bool(_DIRECTIVE.search(fold(text)))


def looks_mathematical(text: str) -> bool:
    t = text.strip()
    if re.search(r"[=<>≤≥∫√π]|->|→|\blim\b", t):
        return True
    return bool(re.search(r"\d", t) and re.search(r"[+\-−×*/^²³()]", t) and len(re.findall(r"[A-Za-zÀ-ÿ]{4,}", t)) <= 2)


_DEF = re.compile(r"(?:^|[;.]\s*)(?:soit|on\s+consid[eè]re|consid[eé]rons)?\s*([a-zA-Z])\s*\(\s*x\s*\)\s*=\s*([^;?]+?)\s*(?=[;]|\.\s|$)", re.I)


def function_defs(context: str) -> Dict[str, str]:
    """Définitions « f(x) = … » trouvées dans une consigne."""
    return {m.group(1): m.group(2).rstrip(" .") for m in _DEF.finditer(context or "")}


def compose(context: str, text: str) -> str:
    """Énoncé complet d'une question = consigne héritée + question (sauf si la question a sa propre consigne).
    Si la consigne définit des fonctions (« Soit f(x)=… »), elles sont substituées dans la question."""
    text = text.strip()
    context = (context or "").strip()
    defs = function_defs(context)
    if defs:
        try:
            from . import intake
            out = intake.expand_context(text, defs)
            if out != text:
                return out
        except Exception:  # noqa: BLE001
            pass
        context = _DEF.sub(" ", context).strip(" ;.:")
    if not context or has_directive(text):
        return text
    return f"{context.rstrip(' :')} : {text}"


def _merge_lines(lines: List[str]) -> List[str]:
    out: List[str] = []
    for raw in lines:
        ln = re.sub(r"\s+", " ", raw.replace("\u00a0", " ")).strip()
        if not ln or _JUNK.match(ln):
            continue
        if out:
            prev = out[-1]
            new_block = bool(_HEADER.match(ln) or _MARKER.match(ln))
            if not new_block and (_is_incomplete(prev) or _CONT_START.match(ln)):
                out[-1] = prev + " " + ln
                continue
        out.append(ln)
    return out


def segment_lines(lines: List[str], ocr: bool = False) -> Dict:
    from .router import REGISTRY, classify_full
    if ocr:
        lines = fix_ocr_lines(lines)
    merged = _merge_lines(lines)
    exercises: List[Dict] = []
    cur: Optional[Dict] = None
    context = ""
    counter = 0

    def new_ex(title: str) -> Dict:
        nonlocal context
        context = ""
        ex = {"title": title or f"Exercice {len(exercises) + 1}", "items": []}
        exercises.append(ex)
        return ex

    for ln in merged:
        h = _HEADER.match(ln)
        if h and not re.match(r"^\s*question", ln, re.I):
            cur = new_ex(f"Exercice {h.group(1)}")
            rest = h.group(2).strip()
            if not rest:
                continue
            ln = rest
        is_marked = bool(_MARKER.match(ln))
        text = clean_statement(ln)
        if not text:
            continue
        if cur is None:
            cur = new_ex("Exercice 1")
        # consigne commune : une phrase qui se termine par « : » ou qui annonce « suivant(e)s »
        announces = text.endswith(":") or bool(re.search(r"suivant(?:e)?s?\b\s*:?$", fold(text)))
        if (announces or (text.rstrip(" .").endswith(":"))) and has_directive(text) and not re.search(r"[=<>]", text.split(":")[0]):
            context = text.rstrip(" :")
            continue
        statement = compose(context, text)
        counter += 1
        item = {"id": f"i{counter}", "check_exponent": suspicious_exponent(text), "text": text,
                "context": context if statement != text else "", "statement": statement, "marked": is_marked}
        try:
            sid, params = classify_full(statement)
            item["detected"] = {"solver_id": sid, "label": ("Équation chimique" if sid == "chemistry_balance" else REGISTRY[sid].label)}
            item["kind"] = "math"
        except InputError as e:
            item["detected"] = None
            item["kind"] = "math" if looks_mathematical(text) else "prose"
            msg = str(e)
            item["hint"] = None if msg in ("NON_RECONNU", "CHIMIE") else msg
        cur["items"].append(item)
    for e in exercises:                      # « Soit f(x)=… » : définition partagée par les questions suivantes
        defs, kept = [], []
        for k, it in enumerate(e["items"]):
            txt = it["text"].strip().rstrip(".")
            if function_defs(txt) and not has_directive(txt) and k < len(e["items"]) - 1 and re.match(r"^(?:soit|on\s+consid[eè]re|consid[eé]rons)?\s*[a-zA-Z]\s*\(\s*x\s*\)\s*=", txt, re.I):
                defs.append(txt)
                continue
            if defs:
                it["context"] = (it.get("context") + " ; " if it.get("context") else "") + " ; ".join(defs)
            kept.append(it)
        e["items"] = kept
        if defs:
            e["statement"] = " ; ".join(defs)
    exercises = [e for e in exercises if e["items"]]
    n_items = sum(len(e["items"]) for e in exercises)
    n_det = sum(1 for e in exercises for i in e["items"] if i["detected"])
    return {"exercises": exercises, "stats": {"exercises": len(exercises), "items": n_items, "recognized": n_det,
                                              "math_unrecognized": sum(1 for e in exercises for i in e["items"] if not i["detected"] and i["kind"] == "math"),
                                              "prose": sum(1 for e in exercises for i in e["items"] if i["kind"] == "prose")}}


def segment_text(text: str, ocr: bool = False) -> Dict:
    return segment_lines(text.splitlines(), ocr)
