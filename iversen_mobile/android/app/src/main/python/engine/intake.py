"""
Résolution d'un ÉNONCÉ COMPLET (plusieurs exercices, plusieurs questions, photo d'une page).

Chaque question est isolée, classée et résolue séparément : une question qui échoue n'empêche jamais les autres.
Les définitions (« Soit f(x) = … ») sont mémorisées et substituées dans les questions suivantes
(« calculer f'(x) », « étudier f », « résoudre f(x) = 0 », « f(3) »…).
"""
from __future__ import annotations

import re
from typing import Callable, Dict, List, Optional

from . import smart_input
from .pro_common import InputError

MAX_ITEMS = 25


def _paren(expr: str) -> str:
    return "(" + expr.strip() + ")"


def _subst_call(expr: str, arg: str) -> str:
    """f(a) -> expr avec x remplacé par (a) (texte)."""
    a = _paren(arg)
    return _paren(re.sub(r"(?<![A-Za-z_])x(?![A-Za-z_(])", a.replace("\\", "\\\\"), expr))


def expand_context(text: str, defs: Dict[str, str]) -> str:
    """Remplace les références aux fonctions définies (f, g, h…) par leur expression."""
    out = text
    for name, expr in defs.items():
        n = re.escape(name)
        pe = _paren(expr)
        # f'(a) : nombre dérivé / tangente
        m = re.search(rf"(?<![A-Za-z]){n}\s*['’′]\s*\(\s*(-?[\w./π]+)\s*\)", out)
        if m and m.group(1) != "x":
            return f"dérivée de {pe} tangente en {m.group(1)}"
        # f'(x) ou f' : dérivée
        out = re.sub(rf"(?<![A-Za-z]){n}\s*['’′]\s*(?:\(\s*x\s*\))?", f" dérivée de {pe} ", out)
        # f(a) : évaluation / substitution
        out = re.sub(rf"(?<![A-Za-z]){n}\s*\(\s*([^()=]*(?:\([^()]*\)[^()=]*)*)\s*\)",
                     lambda m: pe if m.group(1).strip() == "x" else _subst_call(expr, m.group(1)), out)
        # mentions nues : « de f », « étudier f », « variations de f »
        out = re.sub(rf"\b(de|du|d['’]|fonction|sur|pour|étudier|etudier|étude)\s+{n}(?![A-Za-z(])", lambda m: m.group(1) + (" " if not m.group(1).endswith(("'", "’")) else "") + pe, out, flags=re.I)
    return out


def solve_one(text: str, defs: Optional[Dict[str, str]], runner: Callable[[str], tuple]) -> dict:
    """Résout une question. `runner(text) -> (solver_id, Correction)` est fourni par l'appelant (isolation + timeout)."""
    raw = smart_input.prepare(text)
    local = dict(defs or {})
    if re.match(r"\s*(?:soit|on\s+(?:consid[eè]re|donne)|consid[eé]rons)\b", raw, re.I):
        for k, v in smart_input.extract_function_definitions(raw).items():
            local[k] = v                                       # une nouvelle définition explicite remplace l'ancienne
    body = raw
    only_def = False
    if local:
        # Une ligne « f(x)=… » seule, sans consigne, reste une étude de fonction (comportement historique).
        if re.fullmatch(r"\s*(?:soit\s+)?[fghpqk]\s*\(\s*x\s*\)\s*=\s*(?!.*\.\s+\S)[^;]+", body, re.I) and not defs:
            only_def = True
        if not only_def:
            body = re.sub(r"^\s*soit\s+[fghpqk]\s*\(\s*x\s*\)\s*=\s*[^;.]+[;.]\s*", "", body, flags=re.I)
            body = expand_context(body, local)
    body = re.sub(r"(?<=[A-Za-z)])\.\s*$", "", body.strip())
    return {"text": body or text, "defs": local}


def split_statement(text: str) -> List[dict]:
    items = smart_input.split_exercises(text)
    if not items and text.strip():
        items = [{"label": "Exercice 1", "text": text.strip(), "group": "", "index": 1}]
    return items[:MAX_ITEMS]
