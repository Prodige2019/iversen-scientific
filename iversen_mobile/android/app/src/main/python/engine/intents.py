"""
Reconnaissance d'intention : « que me demande-t-on de faire ? » à partir d'un énoncé en français.

Ce module complète l'ancien routeur avec les familles d'exercices qui n'étaient pas reconnues :
calculer / simplifier / développer / factoriser, nombres complexes, matrices, suites, binomiale,
sommes, développements limités, éléments simples, intégrales écrites avec ∫, systèmes « … et … »,
équations sur un intervalle, statistiques descriptives.

`classify_new` renvoie (solver_id, params) ou None (alors l'ancien routeur prend le relais).
Il ne devine JAMAIS en silence : quand l'intention est ambiguë, il renvoie None et le routeur
propose des suggestions à l'élève.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Dict, List, Optional, Tuple

from . import smart_input
from .pro_common import InputError, normalize_text

Result = Optional[Tuple[str, Dict[str, str]]]

_KNOWN_WORDS = {
    "sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan", "asin", "acos", "atan", "sinh", "cosh", "tanh",
    "sh", "ch", "th", "ln", "log", "lg", "exp", "sqrt", "abs", "pi", "oo", "max", "min", "floor", "ceiling", "log10", "log2",
    "logb", "cbrt", "sign", "dx", "dt", "binomial", "factorial", "gcd", "lcm", "mod",
}


def ascii_lower(s: str) -> str:
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return s.lower()


def has_variable(expr: str) -> bool:
    """Vrai si l'expression contient une lettre-variable (hors fonctions connues et constantes)."""
    t = re.sub(r"[A-Za-zµ]{2,}", lambda m: "" if m.group().lower() in _KNOWN_WORDS else m.group(), expr)
    t = re.sub(r"(?<![A-Za-z])[eE](?![A-Za-z])", "", t)         # nombre e
    t = re.sub(r"(?<=\d)[eE](?=[-+]?\d)", "", t)                 # notation 1e-5
    return bool(re.search(r"[A-Za-z]", t))


def is_numeric_expr(expr: str) -> bool:
    return bool(expr.strip()) and not has_variable(expr) and bool(re.search(r"\d|pi|π|e\b|oo", expr))


def _clean_body(s: str) -> str:
    s = s.strip().strip(".").strip()
    s = re.sub(r"^(?:l['’]\s*expression|l['’]\s*expression\s+suivante|l['’]\s*expression\s+de|la\s+fonction|f\s*\(\s*x\s*\)\s*=|a\s*\(\s*x\s*\)\s*=|a\s*=|e\s*=|e\s*\(\s*x\s*\)\s*=|:)\s*", "", s, flags=re.I)
    s = re.sub(r"^(?:suivante?|suivants?)\s*:?\s*", "", s, flags=re.I)
    return s.strip(" :")


_VERB_EXPAND = re.compile(r"^\s*(?:d[eé]velopp\w*)(?:\s+(?:puis|et)\s+(?:r[eé]duire|r[eé]duis\w*|ordonn\w*))*\s*:?\s*(.+)$", re.I)
_VERB_FACTOR = re.compile(r"^\s*(?:factoris\w*|mettre\s+sous\s+forme\s+factoris[eé]e?|[eé]crire\s+sous\s+forme\s+factoris[eé]e?)\s*:?\s*(.+)$", re.I)
_VERB_SIMPLIFY = re.compile(r"^\s*(?:simplifi\w*|r[eé]duire|r[eé]duis|[eé]crire\s+sous\s+la\s+forme\s+la\s+plus\s+simple|mettre\s+sous\s+forme\s+irr[eé]ductible|mettre\s+au\s+m[eê]me\s+d[eé]nominateur)\s*:?\s*(.+)$", re.I)
_VERB_CALC = re.compile(r"^\s*(?:calcul\w*|[eé]valu\w*|effectu\w+|donner\s+la\s+valeur\s+(?:exacte\s+)?de|valeur\s+(?:exacte\s+)?de|combien\s+(?:fait|vaut|font))\s*:?\s*(?:la\s+valeur\s+(?:exacte\s+)?(?:de\s+)?)?(.+)$", re.I)


def _split_unknown_commas(s: str) -> List[str]:
    return [p.strip() for p in re.split(r"\s*(?:;|\bet\b|\n)\s*", s) if p.strip()]


def classify_new(raw: str) -> Result:  # noqa: C901 - table de règles, volontairement linéaire
    raw = raw.strip()
    low = ascii_lower(raw)

    # ------------------------------------------------------------------ tangente
    mt = re.search(r"tangente\s+(?:[aà]|de|au|[aà]\s+la\s+courbe\s+de)\s*(?:la\s+courbe\s+(?:de\s+)?)?(?:f\s*\(\s*x\s*\)\s*=\s*)?(.+?)\s+(?:en|au\s+point\s+d['’]abscisse|au\s+point)\s*(?:x\s*=\s*|x0\s*=\s*)?(-?[\d./]+|[-\w./π]+)\s*\.?\s*$", raw, re.I)
    if mt:
        return "derivative", {"f": _clean_body(mt.group(1)), "at": mt.group(2)}

    # ------------------------------------------------------------------ ∫ ... dx
    m = re.match(r"^\s*(?:calcul\w*\s+)?(?:l['’]\s*)?∫\s*(?:\[\s*([^;\]]+?)\s*;\s*([^\]]+?)\s*\]\s*|_?\(?\s*([-+]?(?:[\d.]+|π|pi|∞|inf))\s*\)?\s*\^\s*\(?\s*([-+]?(?:[\d.]+|π|pi|∞|inf))\s*\)?\s+)?(.+?)\s*(?:d[xt])?\s*\.?\s*$", raw, re.I)
    if m:
        a = (m.group(1) or m.group(3) or "").strip()
        b = (m.group(2) or m.group(4) or "").strip()
        f = re.sub(r"\s*d[xt]\s*$", "", m.group(5)).strip()
        return "primitive_integral", {"f": f, "a": a.replace("(", "").replace(")", ""), "b": b.replace("(", "").replace(")", "")}

    # ------------------------------------------------------------------ sommes
    m = re.search(r"(?:somme|∑|σ|sigma)\s*(?:de\s+|pour\s+)?(?:_?\(?\s*)?([a-zA-Z])\s*=\s*([^\s^à]+?)\s*(?:\)?\s*\^\s*\(?|\s+(?:a|à|jusqu['’]?\s*[aà])\s+)\s*([^\s()]+)\)?\s*(?:de\s+|:|\()?\s*(.+?)\)?\s*$", raw, re.I)
    if m and "=" not in m.group(4):
        return "series_sum", {"term": m.group(4).strip(), "var": m.group(1), "lo": m.group(2).strip(), "hi": m.group(3).strip()}
    m = re.search(r"somme\s+(?:des\s+termes\s+)?(?:de|des)\s+(-?\w+)\s+(?:a|à|jusqu['’]?\s*[aà])\s+(\w+)\s+(?:de|des)\s+(.+?)\s*$", raw, re.I)
    if m and "=" not in m.group(3):
        term = m.group(3).strip()
        mv = re.findall(r"(?<![A-Za-z])([ijkmn])(?![A-Za-z(])", term)
        var = mv[0] if mv else "k"
        return "series_sum", {"term": term, "var": var, "lo": m.group(1), "hi": m.group(2)}
    m = re.match(r"^\s*sum\s*\(\s*(.+?)\s*,\s*([a-zA-Z])\s*,\s*([^,]+?)\s*,\s*([^,]+?)\s*\)\s*$", raw, re.I)
    if m:
        return "series_sum", {"term": m.group(1), "var": m.group(2), "lo": m.group(3), "hi": m.group(4)}

    # ------------------------------------------------------------------ développement limité
    if re.search(r"d[eé]veloppement\s+limit[eé]|\bdl\b|taylor|maclaurin|d[eé]veloppement\s+en\s+s[eé]rie", raw, re.I):
        mo = re.search(r"ordre\s+(\d+)", low) or re.search(r"\bo\s*\(\s*x\s*\^?\s*(\d+)\s*\)", low)
        order = mo.group(1) if mo else "4"
        ma = re.search(r"(?:en|au\s+voisinage\s+de|autour\s+de|x\s*(?:->|→)\s*|a\s*=\s*)\s*(-?[\d.]+|0)\b", low)
        a = "0"
        mb = re.search(r"(?:en|au voisinage de|autour de)\s*(?:x\s*=\s*)?(-?\d+(?:[.,]\d+)?)\s*(?:a l['’]ordre|$|,|;)", low)
        if mb:
            a = mb.group(1)
        elif ma:
            a = ma.group(1)
        mf = re.search(r"(?:de|du|d['’]|:)\s*(?:la\s+fonction\s+)?(?:f\s*\(\s*x\s*\)\s*=\s*)?(.+?)(?:\s+(?:a\s+l['’]ordre|en\s+[-\d]|au\s+voisinage|autour|ordre)\b|\s*$)", raw, re.I)
        body = _clean_body(mf.group(1)) if mf else ""
        body = re.sub(r"^(?:d[eé]veloppement\s+limit[eé]\w*|dl|taylor)\s*(?:de|d')?\s*", "", body, flags=re.I)
        if body:
            return "taylor", {"f": body, "a": a, "n": order}

    # ------------------------------------------------------------------ éléments simples
    m = re.search(r"(?:d[eé]compos\w*|[eé]crire)\s+(?:en\s+)?[eé]l[eé]ments?\s+simples?\s*(?:de\s*|:)?\s*(.+)$", raw, re.I)
    if m:
        return "partial_fractions", {"expr": _clean_body(m.group(1))}

    # ------------------------------------------------------------------ nombres complexes
    if re.search(r"\b(module|argument|conjugu\w*|forme\s+(?:trigonom\w*|exponentielle|alg[eé]brique)|partie\s+(?:r[eé]elle|imaginaire)|nombre\s+complexe)\b", low) and re.search(r"(?<![A-Za-z])[iIj](?![A-Za-z])", raw):
        z = re.sub(r"\b(?:calcul\w*|d[eé]termin\w*|donner|[eé]crire|trouver|le|la|les|du|de|des|d['’]|module|argument|conjugu[eé]?e?|forme\s+\w+|alg[eé]brique|trigonom[eé]trique|exponentielle|partie\s+r[eé]elle|partie\s+imaginaire|nombre\s+complexe|complexe|suivant|z\s*=|et|ainsi\s+que)\b", " ", raw, flags=re.I)
        z = re.sub(r"\bz\s*=", " ", z)
        z = re.sub(r"[,:;]", " ", z)
        z = re.sub(r"\s+", " ", z).strip()
        if z:
            return "complex_nb", {"z": z}

    # ------------------------------------------------------------------ matrices
    if re.search(r"\b(matrice|d[eé]terminant|inverse|transpos[eé]e|rang)\b|\bdet\s*\(", low) and (re.search(r"\[\s*\[", raw) or ";" in raw or "pmatrix" in raw):
        mm = re.search(r"(\[\s*\[.*\]\s*\]|(?:-?[\w./]+(?:\s*,\s*-?[\w./]+)+\s*;\s*)+-?[\w./]+(?:\s*,\s*-?[\w./]+)+)", raw, re.S)
        if mm:
            return "matrix_calc", {"A": mm.group(1), "B": "", "op": "étude de A"}

    # ------------------------------------------------------------------ suites
    ms = re.search(r"u\s*_?\s*[\(\{]?\s*n\s*\+\s*1\s*[\)\}]?\s*=\s*([^,;\n]+?)\s*(?:[,;]|\bet\b|\bavec\b|\bavec\s+u\b|$)", raw, re.I)
    if ms:
        mu0 = re.search(r"u\s*_?\s*[\(\{]?\s*([01])\s*[\)\}]?\s*=\s*(-?[\w./]+)", raw, re.I)
        if mu0:
            rec = re.sub(r"u\s*_?\s*[\(\{]?\s*n\s*[\)\}]?", "u", ms.group(1), flags=re.I)
            return "sequence_calc", {"u0": mu0.group(2), "rec": rec.strip(), "start": mu0.group(1)}

    # ------------------------------------------------------------------ loi binomiale
    mb = re.search(r"(?<![A-Za-z])B\s*\(\s*(\d+)\s*[;,]\s*(0?[.,]\d+|[01]|\d+\s*/\s*\d+)\s*\)", raw)
    if mb and re.search(r"[A-Za-z]\s*\(\s*[-\d.]+\s*[;,]\s*[-\d.]+\s*\)", raw[:mb.start()] + raw[mb.end():]):
        mb = None                                           # B(3;5) est plutôt un point que la loi B(n;p)
    if mb or re.search(r"loi\s+binomiale", low):
        n_ = mb.group(1) if mb else (re.search(r"\bn\s*=\s*(\d+)", low) or [None, None])[1]
        p_ = mb.group(2) if mb else (re.search(r"\bp\s*=\s*([\d./]+)", low) or [None, None])[1]
        k_ = (re.search(r"\bk\s*=\s*(\d+)", low) or re.search(r"p\s*\(\s*x\s*=\s*(\d+)\s*\)", low) or [None, ""])[1]
        if n_ and p_:
            return "binomial_calc", {"n": n_, "p": p_, "k": k_ or ""}

    # ------------------------------------------------------------------ statistiques
    if re.search(r"\b(moyenne|m[eé]diane|[eé]cart[- ]type|variance|quartile|[eé]tendue|mode)\b", low) and len(re.findall(r"\d", raw)) >= 3:
        vals = re.search(r"((?:-?\d+(?:[.,]\d+)?\s*[;,\s]\s*){2,}-?\d+(?:[.,]\d+)?)", raw)
        if vals:
            return "descriptive", {"values": vals.group(1).replace(",", ";") if ";" not in vals.group(1) and re.search(r"\d,\s*\d", vals.group(1)) and " " in vals.group(1) else vals.group(1), "freq": ""}

    # ------------------------------------------------------------------ géométrie analytique à partir de points nommés
    pts = re.findall(r"(?<![A-Za-z])([A-Z])\s*\(\s*(-?[^;,()]+?)\s*[;,]\s*(-?[^;,()]+?)\s*\)", raw)
    if len(pts) >= 2:
        P_ = {n: f"({a.strip()} ; {b.strip()})" for n, a, b in pts}
        names = list(P_)
        if len(names) == 2 and re.search(r"distance|longueur|milieu|norme|vecteur|AB\b", raw):
            if re.search(r"droite|[eé]quation|pente|coefficient", low):
                return "lines", {"mode": "équation par deux points", "a": P_[names[0]], "b": P_[names[1]], "c": ""}
            return "segment", {"A": P_[names[0]], "B": P_[names[1]]}
        if len(names) == 2 and re.search(r"droite|[eé]quation|pente|coefficient", low):
            return "lines", {"mode": "équation par deux points", "a": P_[names[0]], "b": P_[names[1]], "c": ""}
        if len(names) == 3 and re.search(r"triangle|aire|p[eé]rim[eè]tre|nature|isoc|[eé]quilat|rectangle", low):
            return "triangle", {"A": P_[names[0]], "B": P_[names[1]], "C": P_[names[2]]}
        if len(names) == 4 and re.search(r"quadrilat|parall[eé]logramme|losange|carr[eé]|rectangle|trap[eè]ze", low):
            return "quadrilateral", {"A": P_[names[0]], "B": P_[names[1]], "C": P_[names[2]], "D": P_[names[3]]}

    # ------------------------------------------------------------------ verbes d'opération sur expression
    body: Optional[str] = None
    for rx, sid in ((_VERB_EXPAND, "expand_expr"), (_VERB_FACTOR, "factor_expr"), (_VERB_SIMPLIFY, "simplify_expr")):
        mm = rx.match(raw)
        if mm:
            body = _clean_body(mm.group(1))
            if sid == "factor_expr" and re.fullmatch(r"\s*\d+\s*", body):
                return None                                       # factorisation d'un entier : ancien solveur
            if sid == "factor_expr" and not has_variable(body):
                return None
            if sid == "simplify_expr" and not has_variable(body):
                return "calculate", {"expr": body}
            if body:
                return sid, {"expr": body}
    mm = _VERB_CALC.match(raw)
    if mm:
        body = _clean_body(mm.group(1))
        # « calculer la dérivée / limite / intégrale… » sont traités par l'ancien routeur
        if body and not re.match(r"(?:la\s+|une\s+)?(?:d[eé]riv|lim|primitive|int[eé]gr|probabilit|moyenne|m[eé]diane|[eé]cart|pgcd|ppcm)", ascii_lower(body)) and "=" not in body and not re.search(r"[<>≤≥]", body):
            if is_numeric_expr(body):
                return "calculate", {"expr": body}
            if has_variable(body) and not re.search(r"\b(?:de|en)\s+f\b|f\s*[('′]", body) and re.fullmatch(r"[\w\s+\-*/^().,²³√πe|]+", body):
                return "simplify_expr", {"expr": body}

    # ------------------------------------------------------------------ expression numérique nue
    bare = raw.rstrip(" .=?")
    if bare and re.fullmatch(r"[\d\s+\-*/^().,!²³√π×÷:%A-Za-z]+", bare) and is_numeric_expr(bare) and not re.search(r"[<>=]", bare):
        if re.search(r"[+\-*/^×÷√!]|\(|sqrt|sin|cos|tan|ln|exp|log", bare):
            return "calculate", {"expr": bare}

    # ------------------------------------------------------------------ système « … et … »
    mt = re.split(r"\s+et\s+|\s*;\s*|\n", re.sub(r"^\s*(?:r[eé]soudre\s+)?(?:le\s+)?(?:syst[eè]me\s*)?(?:suivant|d['’][eé]quations)?\s*:?\s*", "", raw, flags=re.I))
    mt = [t.strip().strip("{}").strip() for t in mt if t.strip()]
    if len(mt) >= 2 and all(t.count("=") == 1 and not re.search(r"[<>≤≥]", normalize_text(t)) for t in mt) and re.search(r"syst[eè]me|\bet\b", low):
        letters = set(re.findall(r"(?<![A-Za-z])([xyzt])(?![A-Za-z])", " ".join(mt)))
        if len(letters) >= 2:
            return "system", {"eqs": "\n".join(mt)}

    # ------------------------------------------------------------------ problème de physique rédigé (texte libre)
    from . import pro_phys_text
    if pro_phys_text.looks_like_phys_text(raw):
        return "phys_text", {"enonce": raw}

    return None
