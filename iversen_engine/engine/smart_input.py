"""
Entrée « intelligente » : tout ce qui rend la saisie tolérante, avant même que SymPy ne voie le texte.

Ce module est volontairement SANS dépendance (pas de SymPy) : il ne manipule que des chaînes.
Il règle une famille entière de bugs de saisie, et pas seulement quelques cas isolés :

* crochets et accolades utilisés comme parenthèses : ``exp[log(x-5)] + 2x``, ``{x+1}*2`` ;
* LaTeX collé depuis un cours ou une IA : ``\\frac{x^2-1}{x-1}``, ``\\sqrt{x+1}``, ``e^{-x}`` ;
* puissances de fonctions à la française : ``sin²x``, ``cos^2 x``, ``sin^2(x)`` ;
* mots de consigne (« Calculer », « Déterminer », « Soit f la fonction définie par ») ;
* restriction d'intervalle (« sur [0 ; 2π] », « dans ]-π ; π] ») ;
* découpage d'un énoncé complet en exercices et en questions.
"""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

# ---------------------------------------------------------------------------
# 1. LaTeX -> texte linéaire
# ---------------------------------------------------------------------------

_LATEX_SIMPLE = [
    (r"\\left|\\right|\\displaystyle|\\,|\\;|\\:|\\!|\\quad|\\qquad|\\big|\\Big|\\bigg|\\Bigg", ""),
    (r"\\cdot|\\times|\\ast", "*"),
    (r"\\div", "/"),
    (r"\\pi\b", "pi"),
    (r"\\infty", "oo"),
    (r"\\leqslant|\\leq|\\le\b", "<="),
    (r"\\geqslant|\\geq|\\ge\b", ">="),
    (r"\\neq|\\ne\b", "!="),
    (r"\\rightarrow|\\longrightarrow|\\to\b|\\mapsto", "->"),
    (r"\\in\b", " dans "),
    (r"\\mathbb\{R\}|\\R\b", "R"),
    (r"\\mathbb\{C\}", "C"),
    (r"\\operatorname\{([A-Za-z]+)\}", r"\1"),
    (r"\\(arcsin|arccos|arctan|sinh|cosh|tanh|sin|cos|tan|cot|ln|log|exp|lim|det)\b", r"\1"),
    (r"\\text\{([^{}]*)\}|\\mathrm\{([^{}]*)\}", r"\1\2"),
    (r"\\\\", " ; "),
]


def _replace_braced(s: str, pattern: str, repl) -> str:
    """Remplace de façon répétée les commandes à arguments entre accolades sans imbrication
    (on traite l'intérieur d'abord, donc l'imbrication est gérée par itérations successives)."""
    rx = re.compile(pattern)
    for _ in range(30):
        new = rx.sub(repl, s)
        if new == s:
            break
        s = new
    return s


def latex_to_plain(s: str) -> str:
    """Convertit du LaTeX courant en notation linéaire lisible par le moteur."""
    if "\\" not in s and "$" not in s:
        return s
    s = s.replace("$", "")
    s = _replace_braced(s, r"\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", lambda m: f"(({m.group(1)})/({m.group(2)}))")
    s = _replace_braced(s, r"\\sqrt\s*\[([^\]]*)\]\s*\{([^{}]*)\}", lambda m: f"(({m.group(2)})^(1/({m.group(1)})))")
    s = _replace_braced(s, r"\\sqrt\s*\{([^{}]*)\}", lambda m: f"sqrt({m.group(1)})")
    s = re.sub(r"\\sqrt\s*([0-9A-Za-z])", r"sqrt(\1)", s)
    s = _replace_braced(s, r"\^\s*\{([^{}]*)\}", lambda m: f"^({m.group(1)})")
    s = _replace_braced(s, r"_\s*\{([^{}]*)\}", lambda m: f"_{m.group(1)}")
    for pat, rep in _LATEX_SIMPLE:
        s = re.sub(pat, rep, s)
    s = re.sub(r"\\int\s*_\{?([^\s^{}]*)\}?\s*\^\{?([^\s{}]*)\}?", r"∫[\1;\2] ", s)
    s = s.replace("\\int", "∫")
    s = s.replace("\\", "")
    return s


# ---------------------------------------------------------------------------
# 2. Crochets / accolades utilisés comme parenthèses
# ---------------------------------------------------------------------------

def _top_level_has(inner: str, chars: str) -> bool:
    depth = 0
    for ch in inner:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif depth == 0 and ch in chars:
            return True
    return False


def group_brackets(s: str) -> str:
    """``exp[log(x-5)]`` -> ``exp(log(x-5))`` ; ``{x+1}*2`` -> ``(x+1)*2``.

    Un crochet n'est converti QUE s'il sert de regroupement. On laisse intacts :
    - les intervalles ``[0 ; 2π]``, ``]-∞ ; 3]`` (contiennent un « ; » ou une virgule de niveau 0),
    - les matrices / listes ``[[1,2],[3,4]]``, ``{1 ; 2 ; 3}`` (idem).
    """
    if not any(c in s for c in "[]{}"):
        return s
    pairs = {"[": "]", "{": "}"}
    out = list(s)
    stack: List[Tuple[str, int]] = []
    matches: List[Tuple[int, int]] = []
    for i, ch in enumerate(s):
        if ch in "([{":
            stack.append((ch, i))
        elif ch in ")]}":
            if stack:
                op, j = stack.pop()
                if (op == "(" and ch == ")") or pairs.get(op) == ch:
                    matches.append((j, i))
    for j, i in matches:
        op = s[j]
        if op == "(":
            continue
        inner = s[j + 1:i]
        if _top_level_has(inner, ";,") or inner.strip().startswith(("[", "{")):
            continue
        out[j], out[i] = "(", ")"
    return "".join(out)


# ---------------------------------------------------------------------------
# 3. Puissances de fonctions : sin²x, cos^2 x, sin^2(x) ...
# ---------------------------------------------------------------------------

_FUNC_NAMES = r"(?:arcsin|arccos|arctan|asin|acos|atan|sinh|cosh|tanh|sin|cos|tan|cot|sh|ch|th|ln|log|exp)"
_FUNC_POW = re.compile(
    rf"(?<![A-Za-z])({_FUNC_NAMES})\s*(?:\^|\*\*)\s*(\(?-?\d+\)?)\s*"
    r"(\([^()]*(?:\([^()]*\)[^()]*)*\)|[0-9]*\.?[0-9]*[A-Za-z]\b(?![\(A-Za-z])|[0-9]+(?:\.[0-9]+)?)"
)


def function_powers(s: str) -> str:
    """``sin^2 x`` / ``sin**2(x)`` / ``cos²(3x)`` -> ``(sin(x))**2`` (sens usuel en lycée français)."""
    def repl(m: "re.Match[str]") -> str:
        f, p, arg = m.group(1), m.group(2), m.group(3)
        if not arg.startswith("("):
            arg = f"({arg})"
        return f"({f}{arg})**{p}"
    for _ in range(4):
        new = _FUNC_POW.sub(repl, s)
        if new == s:
            break
        s = new
    return s


# ---------------------------------------------------------------------------
# 4. Restriction d'intervalle en fin de question
# ---------------------------------------------------------------------------

_INTERVAL_TAIL = re.compile(
    r"\s*[,;]?\s*(?:sur|dans|pour\s+x\s*(?:∈|dans|appartenant\s+[aà])|x\s*∈|avec\s+x\s*∈)\s*"
    r"(?:l['’]\s*intervalle\s*)?([\[\]\(][^\[\]\(\)]*?[;,][^\[\]\(\)]*?[\[\]\)])\s*\.?\s*$",
    re.I,
)


def split_interval(text: str) -> Tuple[str, Optional[str]]:
    """Sépare « résoudre cos x = sin x sur [0 ; 2π] » en (« résoudre cos x = sin x », « [0 ; 2π] »)."""
    m = _INTERVAL_TAIL.search(text)
    if not m:
        return text, None
    return text[:m.start()].strip(), m.group(1).strip()


# ---------------------------------------------------------------------------
# 5. Mots de consigne
# ---------------------------------------------------------------------------

_NUM_MARK = r"(?:\(?\d{1,2}\s*(?:°\s*\)?|\)|[.:](?=\s))|\(?[a-hA-H]\s*(?:\)|\.(?=\s))|[IVX]{1,4}\s*(?:\)|\.(?=\s)))"

_FILLER_PREFIX = re.compile(
    r"^\s*(?:(?:exercice|exo|probl[eè]me|question|partie)\s*[\dIVXa-z]*\s*[:.\-–)]*\s*)?"
    rf"(?:{_NUM_MARK}\s*)?"
    r"(?:[-–•*]\s+)?",
    re.I,
)

_SOIT = re.compile(
    r"^\s*(?:soit|on\s+(?:consid[eè]re|donne)|consid[eé]rons|d[eé]finissons)\s+"
    r"(?:la\s+|l['’]\s*|une\s+|un\s+|le\s+)?(?:fonction|suite|application|polyn[oô]me|[eé]quation|expression)?\s*"
    r"(?:num[eé]rique\s+)?(?:r[eé]elle\s+)?(?:de\s+la\s+variable\s+r[eé]elle\s+x\s+)?",
    re.I,
)

_DEFINED_BY = re.compile(r"\s*(?:d[eé]finie?s?\s+(?:sur\s+\S+\s+)?(?:par|comme|ainsi)|telle?s?\s+que|:)\s*", re.I)

_VERB_PREFIX = re.compile(
    r"^\s*(?:(?:veuillez|il\s+faut|on\s+demande\s+de|je\s+voudrais|pouvez-vous)\s+)?"
    r"(?:calculer|calcule|d[eé]terminer|d[eé]termine|trouver|trouve|donner|donne|"
    r"[eé]crire|[eé]cris|r[eé]soudre|r[eé]sous|r[eé]solution\s+de|r[eé]solvez|r[eé]soudre\s+dans\s+[ℝR]\s*:?)\s+"
    r"(?:(?:l['’]\s*|la\s+|le\s+|les\s+|une\s+|un\s+|des\s+|du\s+|de\s+)\s*)?",
    re.I,
)


def strip_numbering(line: str) -> str:
    """Retire « Exercice 3 : », « 2) », « b. », « I. », « - » en début de ligne."""
    prev = None
    s = line
    for _ in range(3):
        if s == prev:
            break
        prev = s
        s = _FILLER_PREFIX.sub("", s, count=1)
    return s.strip()


# ---------------------------------------------------------------------------
# 6. Découpage d'un énoncé complet
# ---------------------------------------------------------------------------

_EX_HEADER = re.compile(r"^\s*(?:exercice|exo|probl[eè]me|partie|activit[eé])\s*(?:n[°o]\s*)?[\dIVXivx]+\b[^\n]*$", re.I)
_Q_START = re.compile(rf"^\s*(?:{_NUM_MARK}|[-–•]\s+)")


def _is_header_only(line: str) -> bool:
    return bool(_EX_HEADER.match(line)) and not re.search(r"[=<>≤≥]", line)


def split_exercises(text: str) -> List[dict]:
    """Découpe un énoncé multi-exercices.

    Retourne une liste de ``{"label": str, "text": str, "group": str}`` — une entrée par question
    exploitable. Une ligne de contexte (« Soit f(x)=… ») est conservée dans ``group`` pour que
    les questions suivantes (« calculer f'(x) ») puissent s'y référer.
    """
    text = text.replace("\r", "\n")
    raw_lines = [ln.strip() for ln in text.split("\n")]
    # Recolle les lignes de continuation (une ligne qui ne commence pas par un marqueur et qui suit
    # une ligne finissant par un opérateur ou commençant par un opérateur).
    merged: List[str] = []
    for ln in raw_lines:
        if not ln:
            continue
        if merged and not _Q_START.match(ln) and not _EX_HEADER.match(ln):
            prev = merged[-1]
            if re.search(r"[=+\-*/^(<>≤≥,;:]$|\bpar$|\bque$|\bet$", prev) or re.match(r"^[=+*/^)<>≤≥]", ln):
                merged[-1] = prev + " " + ln
                continue
        merged.append(ln)

    items: List[dict] = []
    group = ""
    ex_label = ""
    counter = 0
    for ln in merged:
        if _is_header_only(ln):
            ex_label = ln.strip(" :.-–")
            group = ""
            continue
        mhead = _EX_HEADER.match(ln)
        body = strip_numbering(ln) if not mhead else re.sub(r"^\s*(?:exercice|exo|probl[eè]me|partie|activit[eé])\s*(?:n[°o]\s*)?[\dIVXivx]+\s*[:.\-–)]*\s*", "", ln, flags=re.I)
        if not body:
            continue
        # Lignes de contexte : « Soit f ... » sans question, définit un objet
        if _SOIT.match(body) and re.search(r"[A-Za-z]\s*(?:\(\s*[xn]\s*\))?\s*=", body) and not re.search(r"\b(calcul|d[eé]termin|r[eé]sou|montr|[eé]tudi|d[eé]riv|prim|int[eé]gr|limite|lim)\w*", body, re.I):
            group = (group + " ; " if group else "") + body
            continue
        counter += 1
        lab = ex_label + (" — " if ex_label else "") + (_label_of(ln, counter))
        items.append({"label": lab, "text": body, "group": group, "index": counter})
    return items


def _label_of(line: str, n: int) -> str:
    m = re.match(rf"^\s*({_NUM_MARK})", line)
    if m:
        return "Question " + m.group(1).strip(" ().:-°")
    return f"Exercice {n}"


# ---------------------------------------------------------------------------
# 7. Assemblage : préparation d'une saisie
# ---------------------------------------------------------------------------

def prepare(s: str) -> str:
    """Pipeline de nettoyage appliqué à TOUTE saisie, avant normalize_text."""
    s = latex_to_plain(s)
    s = group_brackets(s)
    s = function_powers(s)
    return s


def extract_function_definitions(context: str) -> dict:
    """« Soit f(x) = x²+1 ; g(x)=ln x » -> {"f": "x²+1", "g": "ln x"}."""
    defs = {}
    for m in re.finditer(r"(?<![A-Za-z])([fghpqk])\s*\(\s*x\s*\)\s*=\s*([^;\n]+?)(?=\s*(?:;|\bet\b|\bg\s*\(|\bh\s*\(|$|\n)|\.\s+[A-ZÉÈÀ])", context):
        defs[m.group(1)] = m.group(2).strip().rstrip(".")
    return defs
