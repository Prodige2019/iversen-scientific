"""
Compréhension d'énoncés rédigés « comme dans un cahier » : texte libre -> (solveur, paramètres).

Le moteur de calcul sait résoudre des formules ; cette couche sait LIRE un énoncé :
« Calculer la dérivée de f(x)=x²e^x », « Déterminer l'ensemble de définition de… », « Soient A(1;2) et
B(3;6). Calculer la distance AB », « Calculer la limite de … quand x tend vers 1 », etc.

Principe : (1) on repère l'intention par mots-clés (insensibles aux accents) ; (2) on extrait la charge
mathématique en retirant le « bruit » de la phrase (verbes, articles, « dans ℝ », « quand x tend vers »…) ;
(3) on laisse les solveurs valider. Rien n'est deviné en silence : si l'intention est ambiguë ou si
l'énoncé est de la prose sans formule, on renvoie « non reconnu » plutôt qu'une réponse fausse.
"""
from __future__ import annotations

import re
from typing import Dict, Optional, Tuple

from .pro_common import InputError, normalize_text

Result = Tuple[str, Dict[str, str]]

_ACC = {
    "à": "a", "â": "a", "ä": "a", "é": "e", "è": "e", "ê": "e", "ë": "e", "î": "i", "ï": "i", "ô": "o", "ö": "o",
    "ù": "u", "û": "u", "ü": "u", "ç": "c", "À": "A", "Â": "A", "É": "E", "È": "E", "Ê": "E", "Î": "I", "Ô": "O",
    "Ù": "U", "Û": "U", "Ç": "C", "œ": "o", "Œ": "O", "’": "'", "‘": "'", "′": "'", "ℝ": "R", "ℂ": "C", "ℕ": "N", "ℤ": "Z", "ℚ": "Q",
}
_TR = str.maketrans(_ACC)
_SUB = str.maketrans("₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹", "01234567890123456789")


def fold(t: str) -> str:
    """Version minuscule sans accents, de MÊME longueur que t (les indices restent alignés)."""
    return t.translate(_TR).lower()


def _fsub(s: str, pattern: str) -> str:
    """Retire en tête de s ce que `pattern` reconnaît dans sa version sans accents (indices alignés)."""
    m = re.match(pattern, fold(s))
    return s[m.end():] if m else s


# ------------------------------------------------------------------ nettoyage
_LEAD = re.compile(
    r"^\s*(?:exercice|exo|probleme|question|partie|activite|ex)\s*\.?\s*\d+\s*[:.)\-–—]*\s*|"   # « Exercice 3 : »
    r"^\s*(?:\(?\d{1,2}\s*[).]|\(?[a-hA-H]\s*[).]|\(?[ivxIVX]{1,4}\s*[).]|[-•*▪●○➢►]|Q\s*\d+\s*[:.)])\s+", re.I)


def clean_statement(t: str) -> str:
    t = t.replace("\u20d7", "").replace("\u00a0", " ").replace("\u202f", " ")
    t = re.sub(r"[ \t]+", " ", t).strip()
    for _ in range(3):                      # « Exercice 2 : 1) a) … »
        n = _LEAD.sub("", t, count=1)
        if n == t:
            break
        t = n.strip()
    return t.rstrip(" .;?!").strip()


_STOP = {  # mots de consigne retirés en tête de phrase pour isoler la formule
    "calculer", "calcule", "determiner", "determine", "donner", "donne", "trouver", "trouve", "etudier", "etudie", "dresser", "dresse",
    "deriver", "derive", "derivee", "factoriser", "developper", "simplifier", "reduire", "effectuer", "evaluer", "resoudre", "resous",
    "ecrire", "exprimer", "montrer", "demontrer", "verifier", "la", "le", "les", "l", "un", "une", "des", "du", "de", "d", "en", "au", "aux",
    "fonction", "expression", "ensemble", "definition", "domaine", "variations", "variation", "tableau", "limite", "primitive", "integrale",
    "nombre", "suivante", "suivant", "suivantes", "suivants", "equation", "inequation", "systeme", "dans", "pour", "par", "sur", "cette", "ce",
    "forme", "complete", "etude", "calcul", "valeur", "exacte", "approchee", "soit", "soient", "definie", "defini", "que", "qui", "est", "a",
    "pgcd", "ppcm", "fraction", "irreductible", "puis", "ensuite", "apres", "et", "ou", "si", "on", "note", "lim", "comparer",
}


def strip_directive(t: str) -> str:
    """Retire les mots de consigne en tête (mots longs uniquement : « e », « x », « f » restent des maths)."""
    s = t
    while True:
        m = re.match(r"\s*([A-Za-zÀ-ÿ]{1,}['’]?)(\s+|(?=[:(])|$)", s)
        if not m:
            break
        w = fold(m.group(1)).rstrip("'")
        if w in _STOP and (len(w) > 1 or w in ("l", "d", "a")):
            s = s[m.end():]
            continue
        break
    return s.lstrip(" :,-").strip()


def cut_tail(expr: str) -> str:
    e = expr
    f = fold(e)
    m = re.search(r"\s(?:quand|lorsque|sur|pour|avec|sachant|ainsi|puis|au point|dans|en deduire|a droite|a gauche)\b", f)
    if m:
        e = e[:m.start()]
    return e.strip(" .;,:")


def _inf(s: str) -> str:
    s = fold(s).strip().replace(" ", "")
    s = s.replace("plusl'infini", "+oo").replace("moinsl'infini", "-oo").replace("l'infini", "oo")
    s = s.replace("+∞", "+oo").replace("-∞", "-oo").replace("−∞", "-oo").replace("∞", "oo").replace("−", "-")
    if s in ("oo", "infini", "+infini"):
        return "+oo"
    if s in ("-oo", "-infini"):
        return "-oo"
    return s.replace("infini", "oo")


def _fx(t: str) -> Optional[str]:
    """Expression après « f(x) = » (ou g, h, u, v)."""
    m = re.search(r"(?:\b|^)[fghuvF]\s*\(\s*x\s*\)\s*(?:=|:|définie par|definie par)\s*(.+)$", t)
    if not m:
        return None
    return cut_tail(m.group(1))


def _expr_after_verbs(t: str) -> str:
    """Charge mathématique d'un énoncé : f(x)=… sinon ce qui suit les mots de consigne."""
    fx = _fx(t)
    if fx:
        return fx
    s = strip_directive(t)
    s = re.sub(r"^[fghuv]\s*\(\s*x\s*\)\s*(?:=)?\s*", "", s)
    return cut_tail(s)


# ------------------------------------------------------------------ points et vecteurs
_NUM = r"[-+−]?\s*(?:\d+(?:[.,]\d+)?(?:/\d+)?|√\s*\d+|π)(?:\s*[-+−*/×]\s*(?:\d+(?:[.,]\d+)?|√\s*\d+|π))*"
_PT = re.compile(rf"(?<![A-Za-z])([A-ZΩΓΔ][']?)\s*\(\s*({_NUM})\s*[;,]\s*({_NUM})(?:\s*[;,]\s*({_NUM}))?\s*\)")
_VEC = re.compile(rf"(?<![A-Za-z])([uvwUVW])\s*\(\s*({_NUM})\s*[;,]\s*({_NUM})(?:\s*[;,]\s*({_NUM}))?\s*\)")


def _coords(g: Tuple[Optional[str], ...]) -> str:
    return "(" + " ; ".join(x.replace("−", "-").replace(" ", "") for x in g if x) + ")"


def find_points(t: str) -> Dict[str, str]:
    t = t.replace("−", "-")
    pts: Dict[str, str] = {}
    for m in _PT.finditer(t):
        pts.setdefault(m.group(1), _coords(m.groups()[1:]))
    return pts


def find_vectors(t: str) -> Dict[str, str]:
    t = t.replace("−", "-")
    out: Dict[str, str] = {}
    for m in _VEC.finditer(t):
        out.setdefault(m.group(1).lower(), _coords(m.groups()[1:]))
    return out


def _letters_pair(f: str, orig: str, words: str) -> Optional[Tuple[str, str]]:
    """« distance AB », « vecteur AB », « [AB] », « (AB) » -> ('A','B')."""
    m = re.search(rf"(?:{words})\s*(?:de\s+)?[\[(]?\s*([A-Z])\s*([A-Z])\s*[\])]?", orig)
    return (m.group(1), m.group(2)) if m else None


# ------------------------------------------------------------------ règles
def _rule_chemistry(t, f) -> Optional[Result]:
    if "equilibr" in f or re.search(r"[A-Za-z0-9\)]\s*(?:->|→|=>|⟶)\s*[A-Z]", t) and re.search(r"[A-Z][a-z]?\d*", t) and "pH" not in t:
        eq = t.split(":", 1)[1].strip() if ":" in t and ("->" in t.split(":", 1)[1] or "→" in t.split(":", 1)[1]) else t
        eq = re.sub(r"^\s*(?:equilibrer|équilibrer)\s*(?:l[’']?\s*equation|l[’']?\s*équation)?\s*(?:de\s+la\s+reaction|chimique)?\s*", "", eq, flags=re.I)
        if re.search(r"->|→|=>|⟶", eq):
            return "chemistry_balance", {"equation": eq.strip()}
    return None


def _rule_ode(t, f) -> Optional[Result]:
    if "equation differentielle" in f or re.search(r"\by\s*['′’]", t):
        m = re.search(r"(y\s*(?:'{1,2}|′{1,2}|’{1,2}).*?)(?=\s+(?:avec|telle|tel|sachant|et que|,\s*y\s*\()|$)", t)
        body = (m.group(1) if m else re.sub(r"^.*?(?=y)", "", t)).strip(" .;")
        ic = ""
        mi = re.search(r"(?:avec|telle que|tel que|sachant que|condition[s]? initiale[s]?\s*:?)\s*(.+)$", t, re.I)
        if mi:
            ic = re.sub(r"\s+et\s+", ", ", mi.group(1)).strip(" .")
        return "ode", {"eq": body, "ic": ic}
    return None


def _target(t: str, f: str):
    """Point visé par une limite -> (cible, côté, texte sans la clause)."""
    side = "les deux"
    rest = t
    m = re.search(r"(?:quand|lorsque)?\s*\bx\s*(?:tend|->|→|⟶)\s*(?:vers\s*)?([^\s,;]+(?:\s*(?:l['’]infini|infini))?)", rest, re.I)
    tgt = None
    if m:
        tgt = m.group(1)
        rest = rest[:m.start()] + " " + rest[m.end():]
    else:
        m = re.search(r"\ben\s+((?:plus|moins)\s+l['’]infini|[+\-−]?\s*(?:∞|oo|infini)|[+\-−]?\s*\d+(?:[.,]\d+)?|π|[+\-−]?\s*[a-z])(?=[\s,;]|$)(?!\s*\()", rest, re.I)
        if m:
            tgt = m.group(1)
            rest = rest[:m.start()] + " " + rest[m.end():]
    if tgt is None:
        return None
    ft = fold(t)
    if re.search(r"\bdroite\b|[⁺+]\s*$", tgt) or "a droite" in ft or re.search(r"\d\s*\+(?!\s*[\d(x])", tgt) or tgt.endswith(("⁺", "+")) and not tgt.startswith("+"):
        side = "à droite (x→a⁺)"
    if "a gauche" in ft or tgt.endswith(("⁻", "-")) and not tgt.startswith("-"):
        side = "à gauche (x→a⁻)"
    tgt = tgt.rstrip("⁺⁻").rstrip("+-") if not tgt.startswith(("+", "-")) or len(tgt) > 1 else tgt
    return _inf(tgt) if re.search(r"inf|∞|oo", fold(tgt)) else tgt.replace("−", "-").replace(",", "."), side, rest


def _rule_limit(t, f) -> Optional[Result]:
    if not re.search(r"\blimite?\b|\blim\b|tend vers|tend\b", f):
        return None
    r = _target(t, f)
    if not r:
        raise InputError("Précisez en quel point calculer la limite (par exemple « quand x tend vers 1 » ou « en +∞ »).")
    tgt, side, rest = r
    expr = _expr_after_verbs(re.sub(r"\blim(?:ite)?\b", " ", rest, flags=re.I))
    expr = re.sub(r"^\s*(?:de|du)\s+", "", expr)
    expr = expr.strip(" ,.;")
    if not expr:
        raise InputError("Fonction introuvable dans l'énoncé de la limite.")
    return "limit", {"f": expr, "a": tgt, "side": side}


def _rule_domain(t, f) -> Optional[Result]:
    if re.search(r"ensemble de definition|domaine|\bdf\b|ensemble de validite", f):
        return "domain", {"f": _expr_after_verbs(t)}
    return None


def _rule_study(t, f) -> Optional[Result]:
    if re.search(r"variation|etudier la fonction|etude de la fonction|etude complete|etudier f\b|etude de f\b|dresser le tableau|etude de fonction|etudier les variations", f):
        return "function_study", {"f": _expr_after_verbs(t)}
    if re.match(r"\s*etud\w*\s+(?:de\s+)?(?:la\s+)?(?:fonction\s+)?[fg]\s*\(", f):
        return "function_study", {"f": _expr_after_verbs(t)}
    return None


def _rule_derivative(t, f) -> Optional[Result]:
    if re.search(r"deriv|\bf\s*['′’]\s*\(|nombre derive|tangente", f):
        at = ""
        m = re.search(r"(?:en\s*x\s*=|en\s+x0\s*=|au point d'abscisse|en\s+)\s*(-?\d+(?:[.,]\d+)?)\s*$", t)
        if m and ("tangente" in f or "nombre derive" in f or "au point" in f):
            at = m.group(1).replace(",", ".")
        expr = _fx(re.sub(r"\bf\s*['′’]\s*\(\s*x\s*\)\s*(?:pour|si|avec)?", " ", t)) or _expr_after_verbs(t)
        expr = re.sub(r"\s*(?:en\s*x\s*=\s*-?\d+(?:[.,]\d+)?|au point d'abscisse.*)$", "", expr)
        return "derivative", {"f": expr, "at": at}
    return None


def _bounds(t: str):
    """Bornes d'une intégrale : ∫₀¹ f, ∫_0^1 f, « de 0 à 1 de f ». Les exposants de f ne sont JAMAIS modifiés."""
    m = re.search(r"∫\s*([₀-₉]+)\s*([⁰-⁹]+)\s*(.+)$", t)
    if m:
        return m.group(1).translate(_SUB), m.group(2).translate(_SUB), m.group(3)
    m = re.search(r"∫\s*_?\{?\s*([-+−]?[\w./π]+?)\s*\}?\s*\^\s*\{?\s*([-+−]?[\w./π∞]+?)\s*\}?\s+(.+)$", t)
    if m:
        return m.group(1), m.group(2), m.group(3)
    m = re.search(r"(?:\bde|\bfrom)\s+([-+−]?[\w./π]+)\s+(?:a|à|jusqu['’]?\s*a|jusqu['’]?à)\s+([-+−]?[\w./π]+)\s*(?:de|,|:|of)?\s*(.+)$", t, re.I)
    if m:
        return m.group(1), m.group(2), m.group(3)
    m = re.search(r"∫\s+(?:de\s+)?([-+−]?[\w./π]+)\s+(?:a|à)\s+([-+−]?[\w./π]+)\s*(?:de)?\s*(.+)$", t)
    if m:
        return m.group(1), m.group(2), m.group(3)
    return None


def _clean_integrand(e: str) -> str:
    e = re.sub(r"\s*\bd\s*[xt]\b\s*$", "", e.strip())
    e = re.sub(r"^\s*(?:de\s+)?(?:la\s+fonction\s+)?", "", e)
    e = re.sub(r"^[fgh]\s*\(\s*x\s*\)\s*=\s*", "", e)
    e = re.sub(r"^\s*I\s*=\s*", "", e)
    return cut_tail(e).strip()


def _rule_integral(t, f) -> Optional[Result]:
    if "primitive" in f:
        return "primitive_integral", {"f": _clean_integrand(_expr_after_verbs(t)), "a": "", "b": ""}
    if "integrale" in f or "∫" in t:
        b = _bounds(t)
        if b:
            lo, hi, e = b
            return "primitive_integral", {"f": _clean_integrand(e), "a": _inf(lo.replace("−", "-")), "b": _inf(hi.replace("−", "-"))}
        body = re.sub(r"^.*?(?:integrale|∫)\s*(?:indefinie)?\s*(?:de|du)?\s*", "", t, flags=re.I)
        return "primitive_integral", {"f": _clean_integrand(body), "a": "", "b": ""}
    return None


_REL = re.compile(r"<=|>=|<|>|≤|≥")


def _rule_solve(t, f) -> Optional[Result]:
    t2 = normalize_text(t)
    has_rel = bool(_REL.search(t2))
    kw = re.search(r"resoudre|resous|equation|inequation|systeme|determiner les solutions|trouver x|trouver les", f)
    if not (kw or has_rel or ("=" in t2 and re.search(r"\bx\b|\by\b", t2))):
        return None
    domain = "ℂ" if re.search(r"dans\s*[ℂC]\b|dans\s+c\b", t) or "dans C" in t else "ℝ"
    body = t
    if ":" in body:
        body = body.split(":", 1)[1]
    else:
        body = _fsub(body, r".*?(?:resoudre|resous)\s*") if re.search(r"resoudre|resous", f) else body
        body = _fsub(body, r"\s*dans\s*[rc]\b\s*")
        body = _fsub(body, r"\s*(?:l')?\s*(?:equation|inequation|systeme)(?:\s+d'inconnue\s+\w)?\s*(?:suivante?)?\s*")
        body = _fsub(body, r"\s*(?:le|les|l')?\s*systeme\s*(?:suivant)?\s*")
    body = body.replace("{", " ").replace("}", " ").replace("\\left", "").replace("\\right", "").replace("⎧", " ").replace("⎨", " ").replace("⎩", " ")
    body = _fsub(body, r"\s*dans\s*[rc]\b\s*[:,]?\s*").strip(" .")
    parts = [p.strip(" .") for p in re.split(r"[;\n]|\s+et\s+(?=[^=]*=)|\s*,\s*(?=[^()]*=)(?![^()]*\))", body) if p.strip(" .")]
    rels = [bool(_REL.search(normalize_text(p))) for p in parts]
    eqs = ["=" in normalize_text(p) and not r for p, r in zip(parts, rels)]
    if len(parts) >= 2 and all(rels):
        return "ineq_system", {"ineqs": "\n".join(parts)}
    if len(parts) >= 2 and all(eqs):
        letters = set(re.findall(r"(?<![A-Za-z])[a-z](?![A-Za-z(])", " ".join(normalize_text(p) for p in parts)))
        if len(letters) >= 2 or "systeme" in f:
            return "system", {"eqs": "\n".join(parts)}
    if len(parts) == 1 and has_rel:
        return "inequality", {"ineq": parts[0]}
    if len(parts) == 1 and "=" in normalize_text(parts[0]):
        return "equation", {"eq": parts[0], "domain": domain}
    return None


def _rule_arithmetic(t, f) -> Optional[Result]:
    m = re.search(r"(pgcd|ppcm)\D*?(-?\d+)\s*(?:[,;]|et)\s*(-?\d+)", f)
    if m:
        return "pgcd_ppcm", {"a": m.group(2), "b": m.group(3)}
    m = re.search(r"bezout\D*(-?\d+)\D+(-?\d+)", f)
    if m:
        return "bezout", {"a": m.group(1), "b": m.group(2)}
    m = re.search(r"division euclidienne\D*(\d+)\D+(\d+)", f)
    if m:
        return "div_euclid", {"a": m.group(1), "b": m.group(2)}
    if re.search(r"facteurs premiers|decompos|nombre premier|est-il premier|diviseurs", f):
        m = re.search(r"(\d{2,})", f)
        if m:
            return "factorisation", {"n": m.group(1)}
    m = re.search(r"base\s*(\d+)", f)
    if m or re.search(r"binaire|hexadecimal|octal", f):
        nums = re.findall(r"(?<![\w.])([0-9A-Fa-f]{1,32})(?![\w.])", re.sub(r"base\s*\d+", " ", t))
        bases = [int(b) for b in re.findall(r"base\s*(\d+)", f)]
        spec = {"binaire": 2, "octal": 8, "hexadecimal": 16}
        for k, v in spec.items():
            if k in f:
                bases.append(v)
        if nums and re.search(r"convert|ecrire|exprimer|passer|nombre|ecriture", f):
            val = nums[0]
            if len(bases) >= 2:
                fb, tb = bases[0], bases[1]
                # « Écrire 1011011 en base 10 (base 2) » : la base entre parenthèses est celle de départ
                if re.search(r"en base\s*\d+\s*\(\s*base\s*\d+\s*\)", f):
                    tb, fb = bases[0], bases[1]
                return "base_conversion", {"value": val, "from_base": str(fb), "to_base": str(tb)}
            if len(bases) == 1:
                src = re.search(r"en base\s*(\d+)", f)
                if re.search(r"(?:^|\s)\(?" + re.escape(val.lower()) + r"\)?\s*_?\s*\(?(?:base\s*)?" + str(bases[0]), f) and not src:
                    return "base_conversion", {"value": val, "from_base": str(bases[0]), "to_base": "10"}
                return "base_conversion", {"value": val, "from_base": "10", "to_base": str(bases[0])}
    return None


_ALG_VERB = re.compile(r"\b(developper|factoriser|factorisation|simplifier|reduire|calculer|effectuer|evaluer|donner la valeur|ecrire sous forme|mettre sous forme)\b")


def _rule_expression(t, f) -> Optional[Result]:
    m = _ALG_VERB.search(f)
    if not m:
        return None
    verb = m.group(1)
    op = {"developper": "développer", "factoriser": "factoriser", "factorisation": "factoriser", "simplifier": "simplifier", "reduire": "simplifier"}.get(verb, "calculer")
    expr = _expr_after_verbs(t)
    expr = re.sub(r"^\s*(?:A|B|C|D|E|F|S|P|N|I)\s*=\s*", "", expr)            # « Calculer A = … »
    e2 = normalize_text(expr)
    if not e2 or "=" in e2 or _REL.search(e2):
        return None
    has_letter = bool(re.search(r"(?<![A-Za-z])[a-z](?![A-Za-z(])", re.sub(r"sqrt|pi", "", e2)))
    numeric_only = not has_letter
    if op == "simplifier" and re.fullmatch(r"\s*\d+\s*/\s*\d+\s*", e2):
        return "fractions", {"expr": expr}
    if numeric_only and re.fullmatch(r"[\d\s+\-*/().]+", e2) and "/" in e2 and op in ("calculer", "simplifier"):
        return "fractions", {"expr": expr}
    if op in ("développer", "factoriser", "simplifier") and numeric_only:
        op = "calculer"
    if op == "calculer" and has_letter:
        op = "simplifier"
    if numeric_only and op == "factoriser" and re.fullmatch(r"\d+", e2):
        return "factorisation", {"n": e2}
    return "expression_ops", {"expr": expr, "op": op}


def _rule_bare_function(t, f) -> Optional[Result]:
    """« f(x)=x³−3x » seul : on étudie la fonction (et non « résoudre f(x)=x³−3x »)."""
    m = re.fullmatch(r"\s*[fghuv]\s*\(\s*x\s*\)\s*=\s*([^=<>≤≥]+?)\s*", t)
    return ("function_study", {"f": m.group(1)}) if m else None


def _rule_stats(t, f) -> Optional[Result]:
    cm = re.search(r"\bC\s*\(\s*(\d+)\s*[,;]\s*(\d+)\s*\)|\bA\s*\(\s*(\d+)\s*[,;]\s*(\d+)\s*\)", t)
    if cm:
        n, k = (cm.group(1), cm.group(2)) if cm.group(1) else (cm.group(3), cm.group(4))
        return "counting", {"n": n, "k": k}
    m = re.search(r"(\d+)\s*(?:elements?|objets?|personnes?|boules?|cartes?|eleves?|lettres?|chiffres?)?\s*parmi\s*(\d+)", f)
    if m and re.search(r"combinaison|arrangement|choisir|tirer|nombre de|façons|facons", f):
        return "counting", {"n": m.group(2), "k": m.group(1)}
    if re.search(r"moyenne|mediane|ecart[- ]type|variance|quartile|etendue|mode\b|serie statistique|statistique", f):
        body = re.sub(r"^.*?(?:de la serie|de la serie statistique|serie|de|:)\s*", "", t, count=1, flags=re.I) if not re.search(r"[:]", t) else t.split(":", 1)[1]
        eff = ""
        me = re.split(r"effectifs?\s*:?", body, flags=re.I)
        if len(me) > 1:
            body, eff = me[0], me[1]
        nums = re.findall(r"-?\d+(?:[.,]\d+)?", body)
        if len(nums) >= 2:
            effs = re.findall(r"\d+", eff)
            return "descriptive", {"values": " ; ".join(n.replace(",", ".") for n in nums), "freq": " ; ".join(effs)}
    return None


def _rule_geometry(t, f) -> Optional[Result]:
    pts = find_points(t)
    vecs = find_vectors(t)
    if len(vecs) >= 2 and re.search(r"produit scalaire|colineaire|orthogonau|perpendiculaire|angle|norme|somme|determinant", f):
        return "vectors", {"u": vecs.get("u", list(vecs.values())[0]), "v": vecs.get("v", list(vecs.values())[1])}
    if re.search(r"barycentre|isobarycentre|centre de gravite", f) and pts:
        wp = re.findall(r"\(\s*([A-Z])\s*[,;]\s*(-?\d+(?:[.,]\d+)?(?:/\d+)?)\s*\)", t)
        if wp and all(k in pts for k, _ in wp):
            lines = []
            for k, w in wp:
                vals = [v.strip() for v in pts[k].strip("()").split(";")]
                lines.append(" ; ".join(vals + [w.replace(",", ".")]))
            return "barycentre", {"pts": "\n".join(lines)}
        if len(pts) >= 2:
            return "barycentre", {"pts": "\n".join(" ; ".join(v.strip() for v in c.strip("()").split(";")) + " ; 1" for c in pts.values())}
    if re.search(r"cercle", f):
        mc = re.search(r"centre\s*([A-ZΩ])?\s*(\(.+?\))?", t)
        mr = re.search(r"rayon\s*(?:egal a|=|de)?\s*(\d+(?:[.,]\d+)?|√\s*\d+)", f) or re.search(r"rayon\s*(?:=|de)?\s*(√\s*\d+)", t)
        center = None
        if mc and mc.group(1) and mc.group(1) in pts:
            center = pts[mc.group(1)]
        elif mc and mc.group(2):
            center = _coords(tuple(x.strip() for x in re.split(r"[;,]", mc.group(2).strip("()"))[:2]))
        if center and mr:
            return "circle", {"mode": "centre et rayon", "d1": center, "d2": mr.group(1).replace(",", "."), "d3": "", "line": ""}
        if "diametre" in f:
            names = re.search(r"diametre\s*\[?\s*([A-Z])\s*([A-Z])\s*\]?", t)
            if names and names.group(1) in pts and names.group(2) in pts:
                return "circle", {"mode": "diamètre", "d1": pts[names.group(1)], "d2": pts[names.group(2)], "d3": "", "line": ""}
        if len(pts) >= 3 and re.search(r"passant par|passe par|circonscrit", f):
            a, b, c = list(pts.values())[:3]
            return "circle", {"mode": "trois points", "d1": a, "d2": b, "d3": c, "line": ""}
        if re.search(r"x\s*\*\*\s*2|x\^2|x²", t) and "=" in t:
            eq = re.sub(r"^.*?(?:cercle|equation)\s*(?:d['’]equation|:)?\s*", "", t, flags=re.I)
            return "circle", {"mode": "équation développée", "d1": eq.strip(" :."), "d2": "", "d3": "", "line": ""}
    if re.search(r"mesure principale|angle oriente|congru|\[2\s*(?:π|pi)\]", f):
        deg = "°" in t or "degre" in f
        val = re.sub(r"^.*?(?:principale|angle)\s*(?:de|du|d['’])?\s*", "", t, flags=re.I).strip(" .:")
        val = val.replace("°", "").replace("rad", "").strip()
        if val:
            return "oriented_angle", {"mode": "mesure en degrés" if deg else "mesure en radians", "v1": val.replace("−", "-"), "v2": ""}
    if len(pts) >= 4 and re.search(r"parallelogramme|losange|carre\b|rectangle|quadrilatere|abcd", f):
        a, b, c, d = list(pts.values())[:4]
        return "quadrilateral", {"A": a, "B": b, "C": c, "D": d}
    if len(pts) >= 3 and re.search(r"triangle|isocele|equilateral|aire|perimetre|nature|rectangle en|circonscrit", f):
        a, b, c = list(pts.values())[:3]
        return "triangle", {"A": a, "B": b, "C": c}
    if len(pts) >= 2 and re.search(r"droite|equation reduite|coefficient directeur|pente", f):
        n = _letters_pair(f, t, "droite|equation de la droite")
        a, b = (pts[n[0]], pts[n[1]]) if n and n[0] in pts and n[1] in pts else list(pts.values())[:2]
        return "lines", {"mode": "équation par deux points", "a": a, "b": b, "c": ""}
    if len(pts) >= 2:
        n = _letters_pair(f, t, r"distance|longueur|vecteur|milieu|segment|norme")
        a, b = (pts[n[0]], pts[n[1]]) if n and n[0] in pts and n[1] in pts else list(pts.values())[:2]
        if re.search(r"milieu", f):
            return "points_basic", {"mode": "milieu de [AB]", "A": a, "B": b}
        if re.search(r"vecteur|coordonnees de ab", f):
            return "points_basic", {"mode": "vecteur AB", "A": a, "B": b}
        if re.search(r"distance|longueur|\bab\b", f):
            return "points_basic", {"mode": "distance AB", "A": a, "B": b}
    return None


def _num(m: Optional[re.Match]) -> Optional[str]:
    return m.group(1).replace(",", ".").replace(" ", "") if m else None


def _rule_physics_chem(t, f) -> Optional[Result]:
    conc = re.search(r"(\d+(?:[.,]\d+)?(?:\s*[x×*]\s*10\s*\^?\s*[-−]?\d+|e[-−]?\d+)?)\s*(?:mol\s*[./]\s*L|mol\.L-?1?|M\b)", t)
    if "ph" in f.split() or re.search(r"\bph\b", f):
        c = None
        if conc:
            c = re.sub(r"\s*[x×*]\s*10\s*\^?\s*([-−]?\d+)", r"e\1", conc.group(1)).replace("−", "-").replace(",", ".").replace(" ", "")
        pka = re.search(r"pka\s*=?\s*(\d+(?:[.,]\d+)?)", f)
        if c and pka and re.search(r"faible|ammoniac|ethano|acetique|nh3|ch3", f):
            kind = "base faible" if re.search(r"base|ammoniac|nh3", f) else "acide faible"
            return "ph_weak", {"kind": kind, "pKa": pka.group(1).replace(",", "."), "c": c}
        if c and re.search(r"acide chlorhydrique|hcl|acide nitrique|hno3|acide fort|acide perchlorique", f):
            return "ph_strong", {"kind": "acide fort", "c": c}
        if c and re.search(r"soude|naoh|potasse|koh|base forte|hydroxyde", f):
            return "ph_strong", {"kind": "base forte", "c": c}
    if re.search(r"plan incline", f):
        m = _num(re.search(r"(\d+(?:[.,]\d+)?)\s*kg", f))
        a = _num(re.search(r"(\d+(?:[.,]\d+)?)\s*°", t)) or _num(re.search(r"(\d+(?:[.,]\d+)?)\s*degres?", f))
        mu = _num(re.search(r"(?:μ|mu|coefficient de frottement|frottement)\s*(?:=|de)?\s*(\d+(?:[.,]\d+)?)", f))
        d = _num(re.search(r"(?:sur|distance de|parcourt|parcouru)\s*(\d+(?:[.,]\d+)?)\s*m\b", f))
        if m and a and d:
            return "incline", {"m": m, "alpha": a, "mu": mu or "0", "d": d, "g": "9.81"}
    if re.search(r"projectile|lance|tir\b|boulet|balle", f) and re.search(r"m\s*/\s*s|m\.s", f):
        mv = re.search(r"(\d+(?:[.,]\d+)?)\s*m\s*/\s*s", f)
        ang = _num(re.search(r"(\d+(?:[.,]\d+)?)\s*°", t)) or _num(re.search(r"angle\s*(?:de)?\s*(\d+(?:[.,]\d+)?)", f))
        h0 = _num(re.search(r"hauteur(?: initiale)?\s*(?:de)?\s*(\d+(?:[.,]\d+)?)\s*m", f)) or "0"
        if mv and ang:
            return "projectile", {"v0": mv.group(1).replace(",", "."), "angle": ang, "h0": h0, "g": "9.81"}
    if re.search(r"\bu\s*=\s*[\d.,]+\s*v|\bi\s*=\s*[\d.,]+\s*a|\br\s*=\s*[\d.,]+\s*(?:ω|ohm)", f) and re.search(r"resistance|intensite|tension|puissance|loi d'ohm", f):
        U = _num(re.search(r"\bu\s*=\s*(\d+(?:[.,]\d+)?)\s*v", f))
        I = _num(re.search(r"\bi\s*=\s*(\d+(?:[.,]\d+)?)\s*a", f))
        R = _num(re.search(r"\br\s*=\s*(\d+(?:[.,]\d+)?)\s*(?:ω|ohm)", f))
        want = "R (Ω)" if "resistance" in f else "I (A)" if "intensite" in f else "U (V)" if "tension" in f else "P (W)"
        return "ohm_power", {"unknown": want, "U": U or "", "I": I or "", "R": R or "", "t": ""}
    return None


# ------------------------------------------------------------------ point d'entrée
_RULES = [_rule_chemistry, _rule_ode, _rule_limit, _rule_study, _rule_domain, _rule_derivative, _rule_integral,
          _rule_geometry, _rule_stats, _rule_arithmetic, _rule_physics_chem, _rule_expression, _rule_bare_function, _rule_solve]


def understand(text: str) -> Result:
    """Énoncé -> (solver_id, params). Lève InputError si l'énoncé n'est pas reconnu."""
    t = clean_statement(text)
    if not t:
        raise InputError("Saisissez un exercice ou une commande.")
    f = fold(t)
    for rule in _RULES:
        r = rule(t, f)
        if r:
            return r
    raise InputError("NON_RECONNU")
