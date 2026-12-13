"""
Outillage commun aux solveurs « pro » (catalogue unifié).

Trois responsabilités :
1. Lecture tolérante des saisies (notation française : ², √, π, ∞, ×, ÷, |x|, "," décimale,
   multiplication implicite, ^ ou **).
2. Mise en forme : ensembles en notation française avec crochets tournés vers
   l'extérieur (]a ; b[, [a ; b], ]-∞ ; a], ...), nombres, vecteurs, points.
3. Registre des solveurs (décorateur `@solver`) : chaque solveur déclare sa
   catégorie, son niveau scolaire et ses champs de saisie ; l'interface génère
   alors le formulaire automatiquement et l'API expose le tout via /api/catalog.

Aucun LLM ne participe aux calculs : tout vient de SymPy / arithmétique exacte.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor, factorial_notation, implicit_multiplication_application, parse_expr, standard_transformations,
)

from .models import Correction, Step
from .set_notation import french_set_latex
from . import smart_input

x, y, z, t = sp.symbols("x y z t", real=True)
n_sym = sp.Symbol("n", integer=True)

_TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor, factorial_notation)

_LOCALS = {
    "x": x, "y": y, "z": z, "t": t,
    "e": sp.E, "pi": sp.pi, "oo": sp.oo, "I": sp.I, "i": sp.I,
    "ln": sp.log, "log": sp.log, "lg": lambda v: sp.log(v, 10), "exp": sp.exp,
    "log10": lambda v: sp.log(v, 10), "log2": lambda v: sp.log(v, 2), "logb": lambda v, b: sp.log(v, b),
    "sqrt": sp.sqrt, "cbrt": sp.cbrt, "abs": sp.Abs, "Abs": sp.Abs,
    "sin": sp.sin, "cos": sp.cos, "tan": sp.tan, "cot": sp.cot,
    "arcsin": sp.asin, "arccos": sp.acos, "arctan": sp.atan, "asin": sp.asin,
    "acos": sp.acos, "atan": sp.atan,
    "sh": sp.sinh, "ch": sp.cosh, "th": sp.tanh, "sinh": sp.sinh, "cosh": sp.cosh, "tanh": sp.tanh,
    "Max": sp.Max, "Min": sp.Min, "floor": sp.floor, "ceiling": sp.ceiling,
}

_SUP = {"⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4", "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9"}


class InputError(ValueError):
    """Saisie illisible ou hors périmètre : message destiné à l'élève, en français."""


class NotRecognized(InputError):
    """L'énoncé n'a pas été compris (prose sans formule, formulation inconnue) : ce n'est pas une erreur de saisie."""


class GuardError(InputError):
    """Saisie refusée d'emblée parce qu'elle bloquerait l'appareil (exposant géant, valeur démesurée).
    Contrairement à une InputError ordinaire, elle ne déclenche JAMAIS de repli vers l'ancien moteur."""


def _latex_to_plain(s: str) -> str:
    """Saisie collée depuis un cours ou Word/LaTeX : \\frac{a}{b}, \\sqrt{x}, \\cdot, \\ln, \\left( ... -> syntaxe simple."""
    if "\\" not in s:
        return s
    for _ in range(6):                                           # fractions imbriquées
        n = re.sub(r"\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", r"((\1)/(\2))", s)
        if n == s:
            break
        s = n
    s = re.sub(r"\\sqrt\s*\{([^{}]*)\}", r"sqrt(\1)", s)
    s = re.sub(r"\\(?:left|right|,|;|:|!|quad|qquad)", " ", s)
    s = s.replace("\\cdot", "*").replace("\\times", "*").replace("\\div", "/").replace("\\pi", "pi").replace("\\infty", "oo")
    s = re.sub(r"\\(sin|cos|tan|ln|log|exp|arcsin|arccos|arctan)\b", r"\1", s)
    return s


def normalize_text(s: str) -> str:
    """Notation scolaire française -> syntaxe SymPy."""
    s = smart_input.group_brackets(smart_input.latex_to_plain(s.strip()))
    s = re.sub("[⁰¹²³⁴⁵⁶⁷⁸⁹]+", lambda m: "**" + "".join(_SUP[c] for c in m.group()), s)
    for a, b in {"×": "*", "·": "*", "÷": "/", "−": "-", "–": "-", "π": "pi", "∞": "oo",
                 "√": "sqrt", "≤": "<=", "≥": ">=", "ℝ": "R", "’": "'", "′": "'"}.items():
        s = s.replace(a, b)
    s = s.replace("²", "**2").replace("³", "**3")
    s = smart_input.function_powers(s)
    s = re.sub(r"sqrt\s*([0-9a-zA-Z]+)", r"sqrt(\1)", s) if "sqrt(" not in s else s
    # décimale française 3,14 -> 3.14 (uniquement entre deux chiffres)
    s = re.sub(r"(?<=\d),(?=\d)", ".", s)
    # |expr| -> Abs(expr) (non imbriqué)
    s = re.sub(r"\|([^|]+)\|", r"Abs(\1)", s)
    # e^x -> exp(x)
    s = re.sub(r"(?<![A-Za-z0-9_])e\s*\^\s*\(([^()]*(?:\([^()]*\)[^()]*)*)\)", r"exp(\1)", s)
    s = re.sub(r"(?<![A-Za-z0-9_])e\s*\^\s*(-?[A-Za-z0-9.]+)", r"exp(\1)", s)
    # X, Y majuscules isolés -> x, y
    s = re.sub(r"(?<![A-Za-z])X(?![A-Za-z])", "x", s)
    s = re.sub(r"(?<![A-Za-z])Y(?![A-Za-z])", "y", s)
    return s


_MAX_INPUT_CHARS = 600
_HUGE_POWER = re.compile(r"(?:\*\*|\^)\s*\(?\s*[-+]?\d{5,}")                       # exposant littéral >= 10 000
_TOWER = re.compile(r"\d\s*(?:\*\*|\^)\s*\(?\s*\d+[^+\-*/]*?(?:\*\*|\^)\s*\(?\s*\d+")  # 9**9**9 : calcul entier gigantesque
_BIG_FACT = re.compile(r"(?:\d{4,}\s*!)|(?:factorial\s*\(\s*\d{4,})")


def guard_dangerous(txt: str) -> None:
    """Motifs qui provoquent un calcul entier gigantesque (en C : impossible à interrompre, même par un délai)."""
    if _HUGE_POWER.search(txt) or _TOWER.search(txt) or _BIG_FACT.search(txt):
        raise GuardError("Exposant ou factorielle démesurés : ce calcul est refusé pour ne pas bloquer l'appareil.")


def _guard_text(txt: str) -> None:
    if len(txt) > _MAX_INPUT_CHARS:
        raise GuardError("Saisie trop longue (600 caractères maximum).")
    guard_dangerous(txt)


_WORD = re.compile(r"[A-Za-zÀ-ÿ]+")


def _check_words(txt: str, extra: Optional[dict]) -> None:
    """Refuse les mots inconnus. Sans ce contrôle, la multiplication implicite lit « droite » comme
    d·r·o·i·t·e et fabrique une réponse absurde au lieu d'une erreur."""
    allowed = set(_LOCALS) | {"factorial", "sign", "Derivative", "Piecewise", "xyz"} | set(extra or {})
    for w in _WORD.findall(txt):
        if w in allowed or (w.isascii() and (len(w) == 1 or (len(w) == 2 and w.islower()))):
            continue
        raise InputError(f"Mot ou symbole non reconnu dans l'expression : « {w} ». Écrivez uniquement la formule (x, +, −, ×, /, ^, sqrt, ln, exp, sin…).")


def P(s, extra: Optional[dict] = None, evaluate: bool = True) -> sp.Expr:
    """Parse une expression (str ou nombre) en expression SymPy exacte."""
    if isinstance(s, (int, float, sp.Basic)):
        return sp.nsimplify(s) if isinstance(s, float) else sp.sympify(s)
    txt = normalize_text(str(s))
    if txt == "":
        raise InputError("Un champ obligatoire est vide.")
    _guard_text(txt)
    _check_words(txt, extra)
    loc = dict(_LOCALS)
    if extra:
        loc.update(extra)
    _check_words(txt, loc)
    try:
        expr = parse_expr(txt, local_dict=loc, transformations=_TRANSFORMS, evaluate=evaluate)
        # 0.5 -> 1/2 : on garde des résultats exacts (pas de 2.0*x dans une correction)
        if isinstance(expr, sp.Basic) and expr.has(sp.Float):
            expr = expr.replace(lambda e: e.is_Float, lambda e: sp.Rational(str(e)))
        if evaluate and isinstance(expr, sp.Basic) and expr.has(sp.zoo, sp.nan):
            raise InputError("Division par zéro (ou expression indéfinie) dans « " + str(s) + " » : le calcul n'est pas défini.")
        return expr
    except InputError:
        raise
    except Exception as e:  # noqa: BLE001
        raise InputError(f"Expression illisible : « {s} » ({type(e).__name__}).") from e


_MAX_ABS = sp.Integer(10) ** 40   # assez pour la masse du Soleil (2e30 kg), pas pour un blocage


def _check_number(v, shown) -> sp.Expr:
    if getattr(v, "free_symbols", None):
        raise InputError(f"Un nombre est attendu ici (reçu : « {shown} » contient des lettres).")
    try:
        bad = v.has(sp.nan, sp.zoo, sp.oo, -sp.oo) or v.is_finite is False
        too_big = v.is_real and v.is_number and abs(v) > _MAX_ABS
    except Exception:  # noqa: BLE001
        bad, too_big = False, False
    if bad:
        raise GuardError(f"Valeur non valide (infinie ou indéfinie) : « {shown} ».")
    if too_big:
        raise GuardError(f"Valeur trop grande : « {shown} » (limite : 10^40).")
    return v


def num(s) -> sp.Expr:
    """Nombre exact (accepte 1.5, 3/4, 1e-5, 2,5, π/3...), fini et de taille raisonnable."""
    if isinstance(s, (int, sp.Basic)):
        return _check_number(sp.sympify(s), s)
    txt = normalize_text(str(s))
    _guard_text(txt)
    m = re.fullmatch(r"\s*([+-]?\d*\.?\d+)[eE]([+-]?\d+)\s*", txt)
    if m:
        if abs(int(m.group(2))) > 60:
            raise GuardError(f"Puissance de 10 démesurée : « {s} ».")
        return _check_number(sp.Rational(m.group(1)) * sp.Integer(10) ** int(m.group(2)), s)
    try:
        v = sp.nsimplify(P(txt), rational=True) if re.fullmatch(r"[\d.\s+\-*/()]+", txt) else P(txt)
    except InputError:
        raise InputError(f"Nombre illisible : « {s} ».")
    return _check_number(v, s)


def parse_interval(s: str) -> sp.Interval:
    """« [0 ; 2π] », « ]-π ; π] », « [0, +oo[ » -> sp.Interval (crochets français tournés vers l'extérieur)."""
    t = str(s).strip().replace("+∞", "oo").replace("∞", "oo").replace("+oo", "oo")
    m = re.fullmatch(r"\s*([\[\]\(])\s*(.+?)\s*[;,]\s*(.+?)\s*([\[\]\)])\s*", t)
    if not m:
        raise InputError(f"Intervalle illisible : « {s} ». Écrivez par exemple [0 ; 2π] ou ]-π ; π].")
    lo, hi = P(m.group(2)), P(m.group(3))
    if lo.is_number and hi.is_number and lo > hi:
        raise InputError("Les bornes de l'intervalle sont dans le mauvais ordre.")
    return sp.Interval(lo, hi, m.group(1) != "[", m.group(4) != "]")


def num_list(s: str) -> List[sp.Expr]:
    """'3 ; 5, 7' -> [3, 5, 7]. Séparateurs : ; espace retour-ligne, ou virgule (sauf décimale)."""
    txt = str(s).replace("\n", ";").replace("\t", ";")
    txt = re.sub(r"(?<=\d),(?=\d)", ".", txt) if ";" not in txt and " " not in txt.strip() else txt
    parts = [p for p in re.split(r"[;\s]+|,(?!\d)", txt) if p.strip() != ""]
    if not parts:
        raise InputError("Aucune valeur saisie.")
    return [num(p) for p in parts]


_POINT = re.compile(r"\(?\s*(-?[^,;()]+?)\s*[,;]\s*(-?[^,;()]+?)\s*(?:[,;]\s*(-?[^,;()]+?)\s*)?\)?\s*$")


def _split_top(txt: str) -> List[str]:
    """Découpe sur ; , ou espaces hors parenthèses (sqrt(3), (1+2)/3 restent entiers)."""
    parts, cur, depth = [], "", 0
    for ch in txt:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if depth == 0 and ch in ";, \t":
            if ch == "," and cur and cur[-1].isdigit():
                pass  # virgule décimale éventuelle gérée avant
            if cur.strip():
                parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur.strip())
    return parts


def vec(s, dim: Optional[int] = None) -> Tuple[sp.Expr, ...]:
    """'(1;2)', 'A(1;2)', '1,2' ou '1 2 3' -> tuple d'expressions exactes."""
    if isinstance(s, (list, tuple)):
        v = tuple(num(c) for c in s)
    else:
        txt = str(s).strip()
        txt = re.sub(r"^[A-Za-z]\w*\s*(?=\()", "", txt)       # "A(1;2)" -> "(1;2)"
        if txt.startswith("(") and txt.endswith(")"):
            depth, ok = 0, True
            for i, ch in enumerate(txt):
                depth += ch == "("
                depth -= ch == ")"
                if depth == 0 and i < len(txt) - 1:
                    ok = False
                    break
            if ok:
                txt = txt[1:-1]
        txt = txt.strip("[] ")
        if ";" not in txt:
            txt = re.sub(r"(?<=\d),(?=\d)", ".", txt) if txt.count(",") <= 1 and " " not in txt.replace(", ", ",") else txt
        v = tuple(num(q) for q in _split_top(txt))
    if dim and len(v) != dim:
        raise InputError(f"Il faut {dim} coordonnées (reçu : « {s} »).")
    if len(v) < 2:
        raise InputError(f"Coordonnées illisibles : « {s} ».")
    return v


# ---------------------------------------------------------------------------
# Mise en forme
# ---------------------------------------------------------------------------

def L(e) -> str:
    """LaTeX d'une expression, avec ∞ signé et virgule décimale évitée (notation point conservée)."""
    if isinstance(e, str):
        return e
    out = sp.latex(e)
    out = out.replace("\\tilde{\\infty}", "\\infty").replace("\\log{", "\\ln{")
    return out


def Lf(e, digits: int = 4) -> str:
    """Valeur approchée (chiffres significatifs) avec virgule décimale française.
    Grands/petits nombres : espace fine pour les milliers ou notation a × 10^n."""
    try:
        v = float(sp.N(e, 15))
    except Exception:  # noqa: BLE001
        return L(e)
    if v == 0:
        return "0"
    a = abs(v)
    if a >= 1e6 or a < 1e-3:
        m, ex = f"{v:.{max(digits - 1, 1)}e}".split("e")
        m = m.rstrip("0").rstrip(".")
        return m.replace(".", "{,}") + "\\times 10^{" + str(int(ex)) + "}"
    if a >= 1e4:
        return f"{round(v):,}".replace(",", "\\,")
    return f"{v:.{digits}g}".replace(".", "{,}")


def Lfix(e, decimals: int = 2) -> str:
    """Nombre avec un nombre fixe de décimales (pH, angles...), virgule française."""
    try:
        v = float(sp.N(e, 15))
    except Exception:  # noqa: BLE001
        return L(e)
    return f"{v:.{decimals}f}".replace(".", "{,}")


def exact_and_approx(e, digits: int = 4) -> str:
    """'\\frac{\\sqrt3}{2} \\approx 0{,}8660' ; seulement l'exact s'il est déjà décimal/entier."""
    ex = sp.nsimplify(e) if isinstance(e, float) else e
    if ex.is_Integer or (ex.is_Rational and sp.denom(ex) in (1, 2, 4, 5, 8, 10, 20, 25, 50, 100)):
        return L(ex)
    return f"{L(ex)} \\approx {Lf(ex, digits)}"


def S_(s: sp.Set) -> str:
    """Ensemble en notation française (crochets tournés vers l'extérieur)."""
    return french_set_latex(s).replace("\\log{", "\\ln{")


def solset(values: Sequence, name: str = "\\mathcal{S}") -> str:
    vals = list(values)
    if not vals:
        return f"{name} = \\varnothing"
    return f"{name} = \\left\\{{ " + " \\; ; \\; ".join(L(v) for v in vals) + " \\right\\}"


def shift(var: str, a) -> str:
    """(var - a) bien signé : shift('x', -3) -> 'x+3', shift('x', 0) -> 'x'."""
    a = sp.sympify(a)
    if a == 0:
        return var
    if a.could_extract_minus_sign():
        return f"{var}+{L(-a)}"
    return f"{var}-{L(a)}"


def boxed(latex: str) -> str:
    return f"\\boxed{{{latex}}}"


def vec_L(v: Sequence, name: Optional[str] = None, arrow: bool = True) -> str:
    body = "\\begin{pmatrix} " + " \\\\ ".join(L(c) for c in v) + " \\end{pmatrix}"
    if name:
        n = f"\\overrightarrow{{{name}}}" if arrow else name
        return f"{n} {body}"
    return body


def pt_L(name: str, p: Sequence) -> str:
    sep = " \\, ; \\, "
    inner = sep.join(L(c) for c in p)
    return f"{name}\\left({inner}\\right)"


# ---------------------------------------------------------------------------
# Construction d'une correction
# ---------------------------------------------------------------------------

def new(title: str, subject: str = "") -> Correction:
    return Correction(exercise_title=title, function_str=subject, subject_line=subject or title)


def add(c: Correction, title: str, latex: str, explanation: str, rule: Optional[str] = None,
        warning: Optional[str] = None, weight: float = 1.0) -> None:
    c.add(Step(title=title, result_latex=latex, explanation=explanation,
               rule_recalled=rule, warning=warning, weight=weight))


def conclude(c: Correction, latex: str, text: str = "") -> Correction:
    add(c, "Réponse", boxed(latex), text or "Résultat final, à recopier sur la copie.", weight=2.0)
    c.compute_score()
    return c


# ---------------------------------------------------------------------------
# Registre des solveurs
# ---------------------------------------------------------------------------

@dataclass
class Field:
    name: str
    label: str
    default: str = ""
    kind: str = "text"             # text | textarea | select
    options: List[str] = field(default_factory=list)
    hint: str = ""
    optional: bool = False


@dataclass
class Solver:
    id: str
    category: str                  # ex: "Analyse", "Géométrie", "Mécanique"
    subject: str                   # "Mathématiques" | "Physique" | "Chimie"
    label: str
    levels: str                    # ex: "6e–3e", "Lycée", "Université"
    fields: List[Field]
    func: Callable[[Dict[str, str]], Correction]
    examples: List[Dict[str, str]] = field(default_factory=list)
    keywords: List[str] = field(default_factory=list)


REGISTRY: Dict[str, Solver] = {}


def solver(id: str, category: str, subject: str, label: str, levels: str, fields: List[Field],
           examples: Optional[List[Dict[str, str]]] = None, keywords: Optional[List[str]] = None):
    def deco(fn):
        REGISTRY[id] = Solver(id, category, subject, label, levels, fields, fn, examples or [], keywords or [])
        return fn
    return deco


def F(name, label, default="", kind="text", options=None, hint="", optional=False) -> Field:
    return Field(name, label, default, kind, options or [], hint, optional)


def run_solver(solver_id: str, params: Dict[str, str]) -> Correction:
    if solver_id not in REGISTRY:
        raise InputError(f"Solveur inconnu : {solver_id}")
    s = REGISTRY[solver_id]
    clean = {f.name: str(params.get(f.name, f.default)).strip() for f in s.fields}
    for f in s.fields:
        if clean[f.name] == "" and not f.optional:
            raise InputError(f"Le champ « {f.label} » est obligatoire.")
        if clean[f.name] and f.kind != "select":
            _guard_text(normalize_text(clean[f.name]))      # exposants/factorielles démesurés : refus immédiat, pour TOUT solveur
    try:
        corr = s.func(clean)
        from .pro_figures import build_figure  # import tardif : pro_figures dépend de ce module
        fig = build_figure(solver_id, clean)
        if fig:
            corr.figure = fig
        return corr
    except InputError:
        raise
    except (ArithmeticError, ValueError, TypeError, IndexError, KeyError, AttributeError, NotImplementedError,
            sp.PoleError, sp.SympifyError, RecursionError, sp.polys.polyerrors.BasePolynomialError) as e:
        # Détail technique volontairement court ; le message guide l'élève vers la cause probable (format).
        raise InputError(
            "Le calcul n'a pas pu aboutir avec ces données. Vérifiez le format des champs "
            f"(exemple fourni dans le formulaire) et les valeurs (dénominateur nul, domaine…). [{type(e).__name__}]"
        ) from e
