"""Analyse : limites, dérivées, ensemble de définition, points anguleux, équations différentielles."""
from __future__ import annotations

from typing import Dict, List

import sympy as sp
from sympy import oo
from sympy.calculus.util import continuous_domain

from . import domain_guard as dg
from .pro_common import (F, InputError, L, Lf, P, S_, add, boxed, conclude, new, num, solver, x, y)

CAT = "Analyse"
PM = {"+": "+\\infty", "-": "-\\infty"}


def _pt(s: str) -> sp.Expr:
    txt = s.strip().replace("+oo", "oo").replace("+∞", "oo").replace("∞", "oo")
    return P(txt)


def _pt_L(a) -> str:
    return "+\\infty" if a == oo else ("-\\infty" if a == -oo else L(a))


def _domain(f: sp.Expr) -> sp.Set:
    try:
        return continuous_domain(f, x, sp.S.Reals)
    except Exception:  # noqa: BLE001
        return sp.S.Reals


def _relations(f: sp.Expr) -> List[tuple]:
    """Conditions d'existence lues sur l'expression TELLE QU'ÉCRITE (non simplifiée) :
    (latex, explication, relation SymPy). Indispensable pour les fonctions imbriquées : SymPy simplifie
    exp(ln(u)) en u dès la lecture et perdrait la condition u > 0."""
    out, seen = [], set()

    def put(key, tex, why, rel):
        if key not in seen:
            seen.add(key)
            out.append((tex, why, rel))

    for pw in f.atoms(sp.Pow):
        b, e = pw.as_base_exp()
        if not b.has(x):
            continue
        if e.has(x):
            put(("pos", b), f"{L(b)} > 0", "base strictement positive (exposant variable)", b > 0)
            continue
        if e.is_negative or (e.is_Rational and e < 0):
            put(("den", b), f"{L(b)} \\neq 0", "dénominateur non nul", sp.Ne(b, 0))
        if e.is_Rational and e.q % 2 == 0:
            put(("rad", b), f"{L(b)} \\geq 0", "radicande positif ou nul", b >= 0)
    for lg in f.atoms(sp.log):
        put(("log", lg.args[0]), f"{L(lg.args[0])} > 0", "argument du logarithme strictement positif", lg.args[0] > 0)
    for tn in f.atoms(sp.tan):
        put(("tan", tn.args[0]), f"\\cos\\left({L(tn.args[0])}\\right) \\neq 0", "la tangente n'existe pas là où le cosinus s'annule", sp.Ne(sp.cos(tn.args[0]), 0))
    for ct in f.atoms(sp.cot):
        put(("cot", ct.args[0]), f"\\sin\\left({L(ct.args[0])}\\right) \\neq 0", "la cotangente n'existe pas là où le sinus s'annule", sp.Ne(sp.sin(ct.args[0]), 0))
    for a in f.atoms(sp.asin, sp.acos):
        u = a.args[0]
        put(("arc", u), f"-1 \\leq {L(u)} \\leq 1", "argument de arcsin/arccos dans [−1 ; 1]", sp.And(u >= -1, u <= 1))
    return out


def _conditions(f: sp.Expr) -> List[tuple]:
    return [(tex, why) for tex, why, _ in _relations(f)]


def _rel_set(rel) -> sp.Set:
    from sympy.solvers.inequalities import solve_univariate_inequality
    if isinstance(rel, sp.Ne):
        return sp.Complement(sp.S.Reals, sp.solveset(sp.Eq(rel.lhs, rel.rhs), x, sp.S.Reals))
    if isinstance(rel, sp.And):
        res = sp.S.Reals
        for a in rel.args:
            res = sp.Intersection(res, _rel_set(a))
        return res
    return solve_univariate_inequality(rel, x, relational=False)


def domain_full(text: str, f_eval: sp.Expr):
    """(ensemble de définition, [(latex, explication)]) : conditions de l'expression écrite ∩ domaine continu de sa forme simplifiée."""
    try:
        fu = P(text, evaluate=False)
    except Exception:  # noqa: BLE001
        fu = f_eval
    rels = _relations(fu)
    dom = sp.S.Reals
    for tex, why, rel in rels:
        try:
            st = _rel_set(rel)
        except Exception as e:  # noqa: BLE001
            raise InputError(f"Impossible de résoudre la condition d'existence « {tex} » automatiquement.") from e
        if isinstance(st, sp.ConditionSet) or (not isinstance(st, (sp.Interval, sp.Union, sp.FiniteSet, sp.Complement, sp.Intersection)) and st not in (sp.S.Reals, sp.S.EmptySet)):
            raise InputError(f"Condition d'existence « {tex} » : ensemble de solutions non borné par intervalles (fonction périodique ?).")
        dom = sp.Intersection(dom, st)
    dom = sp.Intersection(dom, _domain(f_eval))
    return sp.simplify(dom) if dom != sp.S.EmptySet else dom, [(tex, why) for tex, why, _ in rels]


def _nice(v: sp.Expr) -> sp.Expr:
    """Valeur exacte lisible : 4ln4−5 -> 8ln2−5 (SymPy renvoie parfois ln(256) − 5)."""
    try:
        # ln(256) -> 8 ln 2 : on décompose les logarithmes d'entiers en facteurs premiers
        w = v.replace(lambda e: isinstance(e, sp.log) and e.args[0].is_Integer and e.args[0] > 3,
                      lambda e: sum(m * sp.log(q) for q, m in sp.factorint(int(e.args[0])).items()))
        return sp.expand_log(w, force=True)       # pas de simplify : il recombinerait 8 ln 2 en ln 256
    except Exception:  # noqa: BLE001
        return v


@solver("domain", CAT, "Mathématiques", "Ensemble de définition", "3e–Université",
        [F("f", "f(x) =", "sqrt(x-1)/(x**2-4)")],
        [{"f": "sqrt(x-1)/(x**2-4)"}, {"f": "ln(x**2-3x+2)"}, {"f": "(x+1)/(x-2)"}], ["domaine", "définition", "df"])
def domain(p):
    f = P(p["f"])
    c = new("Ensemble de définition", f"f(x) = {L(f)}")
    add(c, "Fonction étudiée", f"f(x) = {L(f)}", "On cherche les valeurs de x pour lesquelles f(x) existe dans ℝ.")
    D, conds = domain_full(p["f"], f)
    if conds:
        add(c, "Conditions d'existence", "\\begin{cases} " + " \\\\ ".join(a for a, _ in conds) + " \\end{cases}",
            "f est définie si et seulement si : " + " ; ".join(b for _, b in conds) + ".", weight=2)
    else:
        add(c, "Conditions d'existence", "\\text{aucune restriction}",
            "Fonction polynomiale, exponentielle, sinus, cosinus… : définie sur ℝ.")
    add(c, "Résolution des conditions", f"D_f = {S_(D)}", "On résout chaque condition et on prend l'intersection des solutions.", weight=2)
    return conclude(c, f"D_f = {S_(D)}")


# ----------------------------------------------------------------------------
# Limites
# ----------------------------------------------------------------------------

def _form(f: sp.Expr, a) -> str:
    """Détection de la forme (in)déterminée en a, sur une écriture numérateur/dénominateur ou somme."""
    num_, den_ = sp.fraction(sp.together(f))
    try:
        ln = sp.limit(num_, x, a)
        ld = sp.limit(den_, x, a)
    except Exception:  # noqa: BLE001
        return ""
    if den_ != 1:
        if ln == 0 and ld == 0:
            return "0/0"
        if ln in (oo, -oo) and ld in (oo, -oo):
            return "∞/∞"
        if ld == 0 and ln != 0:
            return "k/0"
        return ""
    return ""


@solver("limit", CAT, "Mathématiques", "Calcul de limite", "Terminale–Université",
        [F("f", "f(x) =", "(x**2-1)/(x-1)"), F("a", "x tend vers", "1", hint="nombre, +oo, -oo"),
         F("side", "Côté", "les deux", "select", ["les deux", "à gauche (x→a⁻)", "à droite (x→a⁺)"])],
        [{"f": "(x**2-1)/(x-1)", "a": "1", "side": "les deux"}, {"f": "(3x**2+x)/(x**2-5)", "a": "+oo", "side": "les deux"},
         {"f": "1/x", "a": "0", "side": "les deux"}, {"f": "sin(x)/x", "a": "0", "side": "les deux"},
         {"f": "x*exp(-x)", "a": "+oo", "side": "les deux"}], ["limite", "lim"])
def limit_solver(p):
    f = P(p["f"])
    a = _pt(p["a"])
    c = new("Calcul de limite", f"\\lim_{{x \\to {_pt_L(a)}}} {L(f)}")
    add(c, "Limite demandée", f"\\lim_{{x \\to {_pt_L(a)}}} {L(f)}", "On étudie le comportement de f quand x se rapproche de la valeur indiquée.")
    finite = a not in (oo, -oo)
    # tentative de substitution directe
    form = _form(f, a)
    if finite:
        try:
            direct = f.subs(x, a)
            if direct.is_finite and direct is not sp.nan and not direct.has(sp.zoo) and not direct.has(sp.nan):
                add(c, "Substitution directe", f"f({L(a)}) = {L(sp.simplify(direct))}",
                    "f est continue en a (opérations usuelles bien définies) : la limite est la valeur de f en a.", weight=2)
                return conclude(c, f"\\lim_{{x \\to {_pt_L(a)}}} f(x) = {L(sp.simplify(direct))}")
        except Exception:  # noqa: BLE001
            pass
    if form:
        names = {"0/0": "\\text{forme indéterminée } \\frac{0}{0}", "∞/∞": "\\text{forme indéterminée } \\frac{\\infty}{\\infty}",
                 "k/0": "\\frac{k}{0},\\ k\\neq 0 \\ \\text{(étude du signe nécessaire)}"}
        add(c, "Nature de la limite", names[form],
            "La substitution donne une forme qui ne permet pas de conclure directement." if form != "k/0" else
            "Le dénominateur tend vers 0 : il faut étudier son signe de part et d'autre.", weight=1)
    # technique
    num_, den_ = sp.fraction(sp.together(f))
    if form == "0/0" and finite and f.is_rational_function(x):
        fac = sp.factor(f)
        add(c, "Factorisation et simplification", f"f(x) = \\frac{{{L(sp.factor(num_))}}}{{{L(sp.factor(den_))}}} = {L(fac)} \\quad (x \\neq {L(a)})",
            "On factorise numérateur et dénominateur pour simplifier le facteur qui s'annule.",
            "a^2-b^2=(a-b)(a+b)", weight=2)
    elif not finite and f.is_rational_function(x):
        add(c, "Termes de plus haut degré", f"f(x) \\sim \\frac{{{L(sp.LT(num_, x))}}}{{{L(sp.LT(den_, x))}}}",
            "En ±∞, une fraction rationnelle a même limite que le quotient de ses termes de plus haut degré.",
            "\\lim_{x\\to\\pm\\infty} \\frac{a_n x^n}{b_m x^m}", weight=2)
    elif f.has(sp.sqrt) or any(pw.exp.is_Rational and pw.exp.q == 2 for pw in f.atoms(sp.Pow)):
        add(c, "Technique : expression conjuguée", "\\sqrt{u}-\\sqrt{v} = \\frac{u-v}{\\sqrt{u}+\\sqrt{v}}",
            "Quand la différence de deux radicaux est indéterminée, on multiplie par l'expression conjuguée.",
            "(a-b)(a+b)=a^2-b^2", weight=1)
    elif f.has(sp.exp) or f.has(sp.log):
        add(c, "Croissances comparées", "\\lim_{x\\to+\\infty}\\frac{e^x}{x^n}=+\\infty,\\quad \\lim_{x\\to+\\infty}\\frac{\\ln x}{x^n}=0,\\quad \\lim_{x\\to 0^+} x^n\\ln x = 0",
            "L'exponentielle l'emporte sur les puissances, qui l'emportent sur le logarithme.", weight=1)
    elif f.has(sp.sin) and finite and a == 0:
        add(c, "Limite usuelle", "\\lim_{x\\to 0}\\frac{\\sin x}{x}=1,\\quad \\lim_{x\\to 0}\\frac{1-\\cos x}{x^2}=\\frac12",
            "On reconnaît une limite de référence (nombre dérivé en 0).", weight=1)
    # calcul
    sides = p["side"]
    try:
        if finite and sides.startswith("à gauche"):
            val = sp.limit(f, x, a, "-")
            lab = f"x \\to {L(a)}^-"
            res = f"\\lim_{{{lab}}} f(x) = {_pt_L(val)}"
        elif finite and sides.startswith("à droite"):
            val = sp.limit(f, x, a, "+")
            lab = f"x \\to {L(a)}^+"
            res = f"\\lim_{{{lab}}} f(x) = {_pt_L(val)}"
        elif finite:
            lg, ld = sp.limit(f, x, a, "-"), sp.limit(f, x, a, "+")
            if lg == ld:
                val = lg
                res = f"\\lim_{{x \\to {L(a)}}} f(x) = {_pt_L(val)}"
            else:
                add(c, "Limites à gauche et à droite",
                    f"\\lim_{{x \\to {L(a)}^-}} f(x) = {_pt_L(lg)} \\qquad \\lim_{{x \\to {L(a)}^+}} f(x) = {_pt_L(ld)}",
                    "Les deux limites sont différentes : f n'a pas de limite en a." if not (lg in (oo, -oo) and ld in (oo, -oo)) else
                    "Les limites à gauche et à droite sont infinies de signes opposés : pas de limite en a, mais une asymptote verticale x = a.",
                    weight=2)
                res = f"f \\text{{ n'a pas de limite en }} {L(a)}"
                val = None
        else:
            val = sp.limit(f, x, a)
            res = f"\\lim_{{x \\to {_pt_L(a)}}} f(x) = {_pt_L(val)}"
    except Exception as e:  # noqa: BLE001
        raise InputError("Cette limite n'a pas pu être déterminée par le moteur : " + str(e)[:80])
    if val is sp.nan or (val is not None and val.has(sp.nan)):
        raise InputError("Limite indéterminée ou inexistante.")
    if val is not None and val in (oo, -oo):
        if finite:
            add(c, "Interprétation graphique", "x = " + L(a) + " \\text{ est asymptote verticale à } \\mathcal{C}_f",
                "La courbe se rapproche indéfiniment de la droite verticale d'équation x = a.", weight=0.5)
    elif val is not None and not finite:
        add(c, "Interprétation graphique", f"y = {L(val)} \\text{{ est asymptote horizontale en }} {_pt_L(a)}",
            "La courbe se rapproche de la droite horizontale d'équation y = ℓ.", weight=0.5)
    add(c, "Calcul de la limite", res, "Résultat obtenu après levée de l'indétermination.", weight=2.5)
    return conclude(c, res)


# ----------------------------------------------------------------------------
# Dérivées
# ----------------------------------------------------------------------------

def _rule_for(f: sp.Expr) -> tuple:
    if f.is_Add:
        return "Somme", "(u+v)'=u'+v'"
    if f.is_Mul:
        num_, den_ = sp.fraction(f)
        if den_ != 1 and den_.has(x):
            return "Quotient", "\\left(\\frac{u}{v}\\right)'=\\frac{u'v-uv'}{v^2}"
        if sum(1 for a in f.args if a.has(x)) >= 2:
            return "Produit", "(uv)'=u'v+uv'"
        return "Produit par une constante", "(ku)'=ku'"
    if f.is_Pow:
        return ("Puissance / composée", "(u^n)'=n\\,u'\\,u^{n-1}")
    if isinstance(f, sp.Function):
        return "Composée", "(g\\circ u)'=u'\\times g'(u)"
    return "Usuelle", "(x^n)'=nx^{n-1}"


@solver("derivative", CAT, "Mathématiques", "Dérivée, variations et tangente", "1re–Université",
        [F("f", "f(x) =", "x**2*exp(x)"), F("at", "Tangente en x₀ (facultatif)", "1", optional=True)],
        [{"f": "x**2*exp(x)", "at": "1"}, {"f": "(2x+1)/(x-3)", "at": ""}, {"f": "ln(x**2+1)", "at": "0"}], ["dérivée", "derive", "tangente", "variations"])
def derivative(p):
    f = P(p["f"])
    c = new("Dérivation", f"f(x) = {L(f)}")
    D, _ = domain_full(p["f"], f)
    add(c, "Ensemble de définition", f"D_f = {S_(D)}", "La dérivation se fait sur l'ensemble où f est définie.")
    rname, rule = _rule_for(f)
    add(c, "Règle appliquée", f"\\text{{{rname}}}", f"La structure de f est « {rname.lower()} » ; on applique la formule de dérivation correspondante.", rule, weight=1.5)
    d = sp.diff(f, x)
    add(c, "Dérivée brute", f"f'(x) = {L(d)}", "Application directe de la règle.", weight=1.5)
    ds = sp.factor(sp.simplify(d))
    add(c, "Dérivée factorisée", f"f'(x) = {L(ds)}", "On factorise pour étudier facilement le signe.", weight=2)
    # signe de f'
    try:
        pos = sp.solveset(ds > 0, x, D) if D != sp.S.Reals else sp.solveset(ds > 0, x, sp.S.Reals)
        neg = sp.solveset(ds < 0, x, D)
        zeros = sp.solveset(sp.Eq(ds, 0), x, D)
        lines = [f"f'(x) > 0 \\iff x \\in {S_(pos)}", f"f'(x) < 0 \\iff x \\in {S_(neg)}"]
        if zeros != sp.S.EmptySet:
            lines.append(f"f'(x) = 0 \\iff x \\in {S_(zeros)}")
        add(c, "Signe de f' et variations", "\\begin{aligned}" + " \\\\ ".join(lines) + "\\end{aligned}",
            "f est strictement croissante là où f' > 0 et strictement décroissante là où f' < 0.",
            "f'>0 \\Rightarrow f \\nearrow \\quad ; \\quad f'<0 \\Rightarrow f \\searrow", weight=2)
        ext = []
        for z0 in (zeros if isinstance(zeros, sp.FiniteSet) else []):
            ext.append(f"f({L(z0)}) = {L(sp.simplify(f.subs(x, z0)))}")
        if ext:
            add(c, "Valeurs aux points critiques", "\\quad ".join(ext), "Extremum local quand f' s'annule en changeant de signe.", weight=1)
    except Exception:  # noqa: BLE001
        pass
    d2 = sp.simplify(sp.diff(d, x))
    add(c, "Dérivée seconde", f"f''(x) = {L(sp.factor(d2))}", "Utile pour la convexité et les points d'inflexion.", weight=0.5)
    if p.get("at", "").strip():
        a = P(p["at"])
        try:
            fa, da = sp.simplify(f.subs(x, a)), sp.simplify(d.subs(x, a))
            tang = sp.simplify(da * (x - a) + fa)
            add(c, f"Tangente en x = {L(a)}",
                f"y = f'({L(a)})(x-{L(a)}) + f({L(a)}) = {L(da)}(x-{L(a)}) + {L(fa)} \\;\\Longrightarrow\\; y = {L(sp.expand(tang))}",
                "Équation de la tangente à la courbe au point d'abscisse a.",
                "y=f'(a)(x-a)+f(a)", weight=2)
        except Exception:  # noqa: BLE001
            raise InputError("Impossible d'évaluer f ou f' en ce point (hors du domaine ?).")
    return conclude(c, f"f'(x) = {L(ds)}")


# ----------------------------------------------------------------------------
# Points anguleux / dérivabilité
# ----------------------------------------------------------------------------

def _break_points(f: sp.Expr) -> List[sp.Expr]:
    pts = set()
    for ab in f.atoms(sp.Abs):
        for r in sp.solve(sp.Eq(ab.args[0], 0), x):
            pts.add(r)
    for pw in f.atoms(sp.Piecewise):
        for _, cond in pw.args:
            for r in sp.solve(sp.Eq(sp.sympify(cond).lhs, sp.sympify(cond).rhs), x) if isinstance(cond, (sp.Rel,)) else []:
                pts.add(r)
    return sorted(pts, key=lambda r: float(r))


@solver("corner_points", CAT, "Mathématiques", "Dérivabilité et points anguleux", "Terminale–Université",
        [F("f", "f(x) =", "Abs(x**2-4)"), F("a", "Point à étudier (vide = détection automatique)", "", optional=True)],
        [{"f": "Abs(x**2-4)", "a": ""}, {"f": "sqrt(x**2)", "a": "0"}, {"f": "Abs(x-1)+x", "a": "1"}], ["point anguleux", "dérivabilité", "demi-tangente"])
def corner_points(p):
    f = P(p["f"])
    pts = [P(p["a"])] if p.get("a", "").strip() else _break_points(f)
    if not pts:
        raise InputError("Aucun point suspect détecté (pas de valeur absolue ni de définition par morceaux). Précisez le point à étudier.")
    c = new("Dérivabilité — points anguleux", f"f(x) = {L(f)}")
    add(c, "Principe", "f'_g(a)=\\lim_{h\\to0^-}\\frac{f(a+h)-f(a)}{h}\\qquad f'_d(a)=\\lim_{h\\to0^+}\\frac{f(a+h)-f(a)}{h}",
        "f est dérivable en a si et seulement si les nombres dérivés à gauche et à droite existent et sont égaux. S'ils existent mais diffèrent, la courbe présente un point anguleux avec deux demi-tangentes.",
        weight=1)
    h = sp.Symbol("h", real=True)
    concl = []
    for a in pts:
        fa = sp.simplify(f.subs(x, a))
        q = (f.subs(x, a + h) - fa) / h
        lg, ld = sp.limit(q, h, 0, "-"), sp.limit(q, h, 0, "+")
        add(c, f"Étude en x = {L(a)}",
            f"f({L(a)}) = {L(fa)} \\quad f'_g({L(a)}) = {_pt_L(lg)} \\quad f'_d({L(a)}) = {_pt_L(ld)}",
            "Calcul des deux limites du taux d'accroissement.", weight=2)
        if lg == ld and lg.is_finite:
            concl.append(f"f \\text{{ dérivable en }} {L(a)},\\ f'({L(a)})={L(lg)}")
        elif lg.is_finite and ld.is_finite:
            concl.append(f"{L(a)} : \\text{{point anguleux}}")
            add(c, "Demi-tangentes",
                f"y = {L(lg)}\\,(x-{L(a)}) + {L(fa)}\\ (x\\le {L(a)}) \\qquad y = {L(ld)}\\,(x-{L(a)}) + {L(fa)}\\ (x\\ge {L(a)})",
                "Les pentes diffèrent : f n'est pas dérivable en a, mais admet deux demi-tangentes distinctes.", weight=1.5)
        else:
            concl.append(f"{L(a)} : \\text{{tangente verticale ou rebroussement}}")
            add(c, "Interprétation", "\\text{nombre dérivé infini}", "Un taux d'accroissement qui tend vers ±∞ indique une tangente verticale (ou un point de rebroussement si les signes diffèrent).", weight=1)
    return conclude(c, " \\; ; \\; ".join(concl))


# ----------------------------------------------------------------------------
# Équations différentielles
# ----------------------------------------------------------------------------

def _ode_parse(s: str):
    ys = sp.Function("y")
    txt = s.replace("’", "'").replace("′", "'")
    txt = txt.replace("y''", "Derivative(y(x),x,x)").replace("y'", "Derivative(y(x),x)")
    txt = __import__("re").sub(r"(?<![A-Za-z_])y(?![A-Za-z_(])", "y(x)", txt)
    loc = {"y": ys}
    if "=" in txt:
        l, r = txt.split("=", 1)
    else:
        l, r = txt, "0"
    return P(l, loc) - P(r, loc), ys


@solver("ode", CAT, "Mathématiques", "Équation différentielle", "Terminale–Université",
        [F("eq", "Équation", "y'' + 2*y' + 5*y = 0", hint="notation : y' et y''"),
         F("ic", "Conditions initiales (facultatif)", "y(0)=1, y'(0)=0", optional=True)],
        [{"eq": "y' = 2*y", "ic": "y(0)=3"}, {"eq": "y'' + 4*y = 0", "ic": "y(0)=1, y'(0)=2"},
         {"eq": "y' + y = x", "ic": ""}, {"eq": "y'' - 3*y' + 2*y = exp(x)", "ic": ""}],
        ["différentielle", "dsolve", "y'"])
def ode(p):
    import re
    expr, yf = _ode_parse(p["eq"])
    yx = yf(x)
    order = 2 if expr.has(sp.Derivative(yx, (x, 2))) else 1
    c = new("Équation différentielle", L(sp.Eq(expr, 0)))
    add(c, "Équation", f"{p['eq'].replace(chr(39), chr(39))}", f"Équation différentielle d'ordre {order}.", weight=0.5)
    # linéaire à coefficients constants ?
    ya, yb, yc = sp.symbols("Ya Yb Yc")
    e2 = expr.subs(sp.Derivative(yx, (x, 2)), yc).subs(sp.Derivative(yx, x), yb).subs(yx, ya)
    poly = sp.Poly(sp.expand(e2), ya, yb, yc) if e2.has(ya) or e2.has(yb) or e2.has(yc) else None
    lin = False
    if poly and poly.total_degree() <= 1:
        co = {m: cf for m, cf in zip(poly.monoms(), poly.coeffs())}
        c0, c1, c2 = co.get((1, 0, 0), 0), co.get((0, 1, 0), 0), co.get((0, 0, 1), 0)
        rest = sp.simplify(co.get((0, 0, 0), 0))
        lin = all(not sp.sympify(k).has(x) for k in (c0, c1, c2))
    if lin and order == 2:
        r = sp.Symbol("r")
        char = c2 * r**2 + c1 * r + c0
        disc = sp.simplify(c1**2 - 4 * c2 * c0)
        add(c, "Équation caractéristique", f"{L(c2)}\\,r^2 + {L(c1)}\\,r + {L(c0)} = 0 \\qquad \\Delta = {L(disc)}",
            "Pour ay'' + by' + cy = 0, on cherche des solutions de la forme e^{rx}.", "ay''+by'+cy=0 \\Rightarrow ar^2+br+c=0", weight=2)
        if disc > 0:
            r1, r2 = sp.solve(char, r)
            add(c, "Cas Δ > 0", f"r_1 = {L(r1)},\\quad r_2 = {L(r2)} \\Rightarrow y_h = \\lambda e^{{{L(r1)}x}} + \\mu e^{{{L(r2)}x}}",
                "Deux racines réelles distinctes.", weight=1)
        elif disc == 0:
            r1 = sp.solve(char, r)[0]
            add(c, "Cas Δ = 0", f"r_0 = {L(r1)} \\Rightarrow y_h = (\\lambda x + \\mu) e^{{{L(r1)}x}}", "Racine double.", weight=1)
        else:
            al = sp.simplify(-c1 / (2 * c2))
            be = sp.simplify(sp.sqrt(-disc) / (2 * c2))
            add(c, "Cas Δ < 0", f"r = {L(al)} \\pm {L(be)}\\,i \\Rightarrow y_h = e^{{{L(al)}x}}\\left(\\lambda\\cos({L(be)}x) + \\mu\\sin({L(be)}x)\\right)",
                "Racines complexes conjuguées α ± iβ.", weight=1)
    elif lin and order == 1:
        add(c, "Équation linéaire d'ordre 1", f"{L(c1)}\\,y' + {L(c0)}\\,y = {L(sp.simplify(-rest))}",
            "Solution = solution de l'équation homogène + une solution particulière.", "y'=ay \\Rightarrow y=\\lambda e^{ax}", weight=1.5)
    # résolution complète
    ics = {}
    if p.get("ic", "").strip():
        for part in re.split(r"[,;]\s*(?=y)", p["ic"]):
            m = re.match(r"\s*y(\'*)\s*\(\s*([^)]*)\)\s*=\s*(.+)", part.replace("’", "'"))
            if not m:
                raise InputError(f"Condition initiale illisible : « {part} »")
            k, x0, v = len(m.group(1)), P(m.group(2)), P(m.group(3))
            key = yf(x0) if k == 0 else sp.Subs(sp.Derivative(yx, (x, k)), x, x0)
            ics[key] = v
    try:
        sol = sp.dsolve(sp.Eq(expr, 0), yx, ics=ics or None)
    except Exception as e:  # noqa: BLE001
        raise InputError("Ce type d'équation différentielle n'est pas résolu automatiquement : " + str(e)[:80])
    rhs = sol.rhs if isinstance(sol, sp.Equality) else sol[0].rhs
    if not ics:
        add(c, "Solution générale", f"y(x) = {L(rhs)}", "C₁, C₂ sont des constantes réelles arbitraires.", weight=3)
        return conclude(c, f"y(x) = {L(rhs)}")
    general = sp.dsolve(sp.Eq(expr, 0), yx)
    grhs = general.rhs
    add(c, "Solution générale", f"y(x) = {L(sp.simplify(grhs))}", "Avant d'utiliser les conditions initiales.", weight=2)
    add(c, "Conditions initiales", ",\\ ".join(f"{L(k)} = {L(v)}" for k, v in ics.items()),
        "Elles fixent les constantes C₁, C₂.", weight=1)
    add(c, "Solution particulière", f"y(x) = {L(rhs)}", "Constantes déterminées par les conditions initiales.", weight=2.5)
    return conclude(c, f"y(x) = {L(rhs)}")


@solver("primitive_integral", CAT, "Mathématiques", "Primitive et intégrale", "Terminale–Université",
        [F("f", "f(x) =", "x*exp(x)"), F("a", "Borne a (facultatif)", "", optional=True), F("b", "Borne b (facultatif)", "", optional=True)],
        [{"f": "x*exp(x)", "a": "", "b": ""}, {"f": "1/(x**2+1)", "a": "0", "b": "1"}, {"f": "cos(x)**2", "a": "0", "b": "pi"},
         {"f": "ln(x)", "a": "1", "b": "e"}], ["primitive", "intégrale", "intégration par parties", "aire"])
def primitive_integral(p):
    f = P(p["f"])
    definite = bool(p.get("a", "").strip() and p.get("b", "").strip())
    a_ = _pt(p["a"]) if definite else None
    b_ = _pt(p["b"]) if definite else None
    subj = f"\\int_{{{_pt_L(a_)}}}^{{{_pt_L(b_)}}} {L(f)}\\,dx" if definite else f"\\int {L(f)}\\,dx"
    c = new("Primitive / intégrale", subj)
    add(c, "Fonction à intégrer", f"f(x) = {L(f)}", "On cherche F telle que F' = f.", weight=0.5)
    if f.is_Mul and sum(1 for q in f.args if q.has(x)) >= 2 and not f.is_rational_function(x):
        add(c, "Technique : intégration par parties", "\\int u\\,v'\\,dx = uv - \\int u'\\,v\\,dx",
            "Produit de deux fonctions de natures différentes : on dérive la plus simple et on intègre l'autre.", "\\int_a^b u v' = [uv]_a^b - \\int_a^b u'v", weight=1.5)
    elif f.is_Pow or isinstance(f, sp.Function):
        add(c, "Technique : primitive usuelle / composée", "\\int u'\\,u^n = \\frac{u^{n+1}}{n+1},\\quad \\int u'e^u = e^u,\\quad \\int \\frac{u'}{u}=\\ln|u|",
            "On reconnaît la forme u'·g(u) ou une primitive de référence.", weight=1)
    try:
        F_ = sp.integrate(f, x)
    except Exception as e:  # noqa: BLE001
        raise InputError("Primitive non calculable par le moteur : " + str(e)[:80])
    if F_.has(sp.Integral):
        raise InputError("Cette fonction n'admet pas de primitive exprimable avec les fonctions usuelles.")
    if F_.has(sp.Piecewise):
        F_ = sp.piecewise_fold(F_)
        F_ = F_.args[0][0] if isinstance(F_, sp.Piecewise) else F_
    F_ = sp.simplify(F_)
    add(c, "Une primitive", f"F(x) = {L(F_)} + C", "Définie à une constante additive près.", weight=2.5)
    chk = sp.simplify(sp.diff(F_, x) - f)
    add(c, "Vérification par dérivation", f"F'(x) = {L(sp.simplify(sp.diff(F_, x)))} = f(x) \\;\\checkmark" if chk == 0 else f"F'(x) - f(x) = {L(chk)}",
        "On dérive le résultat pour retrouver f.", weight=1)
    if not definite:
        return conclude(c, f"F(x) = {L(F_)} + C")
    lo, hi = sp.Min(a_, b_), sp.Max(a_, b_)
    dom = _domain(f)
    try:
        ok = sp.Interval(lo, hi).is_subset(dom)
    except Exception:  # noqa: BLE001
        ok = True
    if ok is False:
        raise InputError("f n'est pas continue sur tout le segment : intégrale impropre, hors périmètre de ce module.")
    val = sp.simplify(F_.subs(x, b_) - F_.subs(x, a_))
    add(c, "Théorème fondamental", f"\\int_{{{_pt_L(a_)}}}^{{{_pt_L(b_)}}} f(x)\\,dx = F({_pt_L(b_)}) - F({_pt_L(a_)}) = {L(sp.simplify(F_.subs(x, b_)))} - \\left({L(sp.simplify(F_.subs(x, a_)))}\\right) = {L(val)}",
        "La constante C s'élimine dans la différence.", "\\int_a^b f=F(b)-F(a)", weight=3)
    if val.is_number:
        add(c, "Valeur approchée", f"\\approx {Lf(val, 5)}", "Aire algébrique sous la courbe (négative si la courbe est sous l'axe).", weight=0)
    return conclude(c, f"\\int_{{{_pt_L(a_)}}}^{{{_pt_L(b_)}}} f(x)\\,dx = {L(val)}")


# ----------------------------------------------------------------------------
# Étude complète de fonction avec tableau de variations
# ----------------------------------------------------------------------------

def _replace_abs(f: sp.Expr, sample) -> sp.Expr:
    g = f
    for a in f.atoms(sp.Abs):
        sg = sp.sign(sp.N(a.args[0].subs(x, sample)))
        g = g.subs(a, a.args[0] if sg >= 0 else -a.args[0])
    return g


def _abs_breaks(f: sp.Expr) -> List[sp.Expr]:
    pts = set()
    for a in f.atoms(sp.Abs):
        for r in sp.solve(sp.Eq(a.args[0], 0), x):
            if r.is_real:
                pts.add(r)
    return sorted(pts, key=lambda v: float(sp.N(v)))


def _val_tex(v) -> str:
    if v == oo:
        return "+\\infty"
    if v == -oo:
        return "-\\infty"
    return L(sp.simplify(v))


def _sample(lo, hi):
    if lo == -oo and hi == oo:
        return sp.Integer(0)
    if lo == -oo:
        return hi - 1
    if hi == oo:
        return lo + 1
    return (lo + hi) / 2


def _fmt(v) -> str:
    """Nombre exact en LaTeX ; valeur approchée (Float) avec virgule décimale française."""
    v = sp.sympify(v)
    return Lf(v, 4) if (v.is_Float or v.has(sp.Float)) else L(v)


def _extremum_text(kind: str, pt, v, ang: bool) -> str:
    approx = sp.sympify(pt).has(sp.Float) or sp.sympify(v).has(sp.Float)
    rel = "\\approx" if approx else "="
    extra = " — point anguleux" if ang else ""
    return "f(" + _fmt(pt) + ") " + rel + " " + _fmt(v) + " \\ (\\text{" + kind + " local" + extra + "})"


def _numeric_zeros(gd: sp.Expr, lo, hi) -> List[sp.Float]:
    """Zéros de gd sur ]lo ; hi[ trouvés numériquement (balayage + dichotomie) quand l'équation gd = 0 n'a pas de
    solution exprimable (ex. 1/x = ln x). Les pôles (changement de signe par infini) sont écartés."""
    import numpy as np
    np.seterr(all="ignore")
    fn = sp.lambdify(x, gd, "numpy")

    def val(t):
        with np.errstate(all="ignore"):
            try:
                r = np.asarray(fn(np.asarray(t, dtype=float)))
            except Exception:  # noqa: BLE001
                return np.full(np.shape(t), np.nan)
        if np.iscomplexobj(r):
            r = np.where(np.abs(r.imag) < 1e-12, r.real, np.nan)
        return np.broadcast_to(r.astype(float), np.shape(t)).copy()

    lo_f = None if lo == -oo else float(sp.N(lo))
    hi_f = None if hi == oo else float(sp.N(hi))
    L0 = lo_f if lo_f is not None else (hi_f - 200 if hi_f is not None else -200.0)
    H0 = hi_f if hi_f is not None else (lo_f + 200 if lo_f is not None else 200.0)
    extra = []
    if lo_f is not None:
        extra += [lo_f + 10.0 ** (-k) for k in range(2, 9)]
    if hi_f is not None:
        extra += [hi_f - 10.0 ** (-k) for k in range(2, 9)]
    xs = np.concatenate([np.linspace(L0, H0, 6001), np.array(extra)])
    xs = np.unique(xs[(xs > (lo_f if lo_f is not None else -np.inf)) & (xs < (hi_f if hi_f is not None else np.inf))])
    ys = val(xs)
    roots: List[float] = []
    for i in range(len(xs) - 1):
        a_, b_ = ys[i], ys[i + 1]
        if not (np.isfinite(a_) and np.isfinite(b_)):
            continue
        if a_ == 0.0:
            roots.append(float(xs[i]))
            continue
        if a_ * b_ < 0:
            l, r_, fl = float(xs[i]), float(xs[i + 1]), float(a_)
            for _ in range(100):
                m = (l + r_) / 2
                fm = float(val(np.array([m]))[0])
                if not np.isfinite(fm):
                    break
                if fl * fm <= 0:
                    r_ = m
                else:
                    l, fl = m, fm
            m = (l + r_) / 2
            fm = abs(float(val(np.array([m]))[0]))
            if np.isfinite(fm) and fm <= 1e-6 * max(abs(a_), abs(b_), 1e-12) + 1e-9:
                roots.append(m)
    out: List[float] = []
    for r_ in sorted(roots):
        if not out or abs(r_ - out[-1]) > 1e-7:
            out.append(r_)
    return [sp.Float(round(r_, 9)) for r_ in out]


@solver("function_study", CAT, "Mathématiques", "Étude complète d'une fonction (tableau de variations)", "1re–Université",
        [F("f", "f(x) =", "(x**2-1)/(x-2)")],
        [{"f": "x**3-3*x+2"}, {"f": "(x**2-1)/(x-2)"}, {"f": "x*exp(-x)"}, {"f": "ln(x)/x"}, {"f": "Abs(x-1)+x"}, {"f": "sqrt(x**2-4)"}],
        ["étude de fonction", "variations", "asymptote", "extremum", "convexité", "tableau de variations"])
def function_study(p):
    f = P(p["f"])
    if not f.has(x):
        raise InputError("La fonction doit dépendre de x.")
    c = new("Étude de fonction", f"f(x) = {L(f)}")
    dom, conds = domain_full(p["f"], f)
    add(c, "Ensemble de définition", (("\\begin{cases} " + " \\\\ ".join(a for a, _ in conds) + " \\end{cases} \\Rightarrow\\ ") if conds else "") + f"D_f = {S_(dom)}",
        ("f existe si " + " ; ".join(b for _, b in conds) + ".") if conds else "Aucune restriction : f est définie sur ℝ.", weight=2)
    try:
        fu = P(p["f"], evaluate=False)
        shown_u = sp.latex(fu, order="none")
        if fu.has(sp.exp) and fu.has(sp.log) and shown_u != L(f):
            add(c, "Simplification de l'expression", f"f(x) = {shown_u} = {L(f)} \\qquad (x \\in D_f)",
                "Les fonctions exponentielle et logarithme se compensent, mais seulement là où l'expression est définie (ci-dessus).",
                "e^{\\ln u}=u\\ (u>0) \\qquad \\ln\\left(e^{u}\\right)=u", weight=1.5)
    except Exception:  # noqa: BLE001
        pass
    # parité
    try:
        fm = f.subs(x, -x)
        if sp.simplify(fm - f) == 0:
            par = "f \\text{ est paire : } f(-x)=f(x)"
        elif sp.simplify(fm + f) == 0:
            par = "f \\text{ est impaire : } f(-x)=-f(x)"
        else:
            par = "f \\text{ n'est ni paire ni impaire}"
        if sp.simplify(f.subs(x, -x)) != 0 and dom.contains(1) != dom.contains(-1):
            par = "\\text{domaine non symétrique : pas de parité}"
        add(c, "Parité", par, "On compare f(−x) à f(x) sur un domaine symétrique par rapport à 0.", "f(-x)=f(x)\\ (\\text{paire}),\\ f(-x)=-f(x)\\ (\\text{impaire})", weight=0.5)
    except Exception:  # noqa: BLE001
        pass
    period = None
    try:
        period = sp.periodicity(f, x)
    except Exception:  # noqa: BLE001
        period = None
    if period is not None and period != 0 and period.is_number:
        add(c, "Périodicité", f"f(x+{L(period)}) = f(x)", f"f est périodique de période {L(period)} : on l'étudie sur une période.", weight=0.5)
        dom = sp.Intersection(dom, sp.Interval(0, period))
    # dérivée
    d = sp.diff(f, x)
    if f.has(sp.Abs):
        brk = _abs_breaks(f)
        pieces = []
        dom_list = list(dom.args) if isinstance(dom, sp.Union) else [dom]
        for I in sorted([i for i in dom_list if isinstance(i, sp.Interval)], key=lambda i: float(sp.N(i.start)) if i.start != -oo else -1e18):
            bounds = [I.start] + [r for r in brk if I.start < r < I.end] + [I.end]     # morceaux DANS le domaine seulement
            for lo, hi in zip(bounds[:-1], bounds[1:]):
                g = _replace_abs(f, _sample(lo, hi))
                pieces.append(f"{L(sp.simplify(sp.diff(g, x)))} & \\text{{si }} x \\in {S_(sp.Interval.open(lo, hi))}")
        add(c, "Dérivée (par morceaux)", "f'(x) = \\begin{cases} " + " \\\\ ".join(pieces) + " \\end{cases}",
            "Avec une valeur absolue, on dérive sur chaque intervalle où l'expression intérieure garde un signe constant ; en chaque point de raccord, f n'est généralement pas dérivable.", "|u| = u \\text{ si } u\\ge0,\\ -u \\text{ sinon}", weight=2.5)
    else:
        ds = sp.factor(sp.simplify(d))
        add(c, "Dérivée", f"f'(x) = {L(ds)}", "On applique les formules de dérivation puis on factorise pour étudier le signe.", weight=2.5)
    # points d'étude et colonnes du tableau
    ivs = list(dom.args) if isinstance(dom, sp.Union) else [dom]
    ivs = sorted([i for i in ivs if isinstance(i, sp.Interval)], key=lambda i: float(sp.N(i.start)) if i.start != -oo else -1e18)
    approx_rows: List[str] = []
    approx_vals: List[sp.Float] = []
    xcols, dcols, fcols = [], [], []
    extrema, verticals, limits_txt = [], [], []
    horizontals = []
    zeros_all = []
    for k, I in enumerate(ivs):
        a, b = I.start, I.end
        inner = set()
        for r in (_abs_breaks(f) if f.has(sp.Abs) else []):
            if a < r < b:
                inner.add(r)
        bounds2 = [a] + sorted(inner, key=lambda v: float(sp.N(v))) + [b]
        # zéros de f' sur chaque sous-intervalle
        zs = set()
        for lo, hi in zip(bounds2[:-1], bounds2[1:]):
            g = _replace_abs(f, _sample(lo, hi)) if f.has(sp.Abs) else f
            gd = sp.simplify(sp.diff(g, x))
            if gd == 0:
                continue  # morceau constant : f' = 0 partout, pas de point critique isolé
            try:
                sol = sp.solveset(sp.Eq(gd, 0), x, sp.Interval.open(lo, hi))
            except Exception:  # noqa: BLE001
                sol = None                       # inconnu : on cherche numériquement (jamais « aucune racine » par défaut)
            if isinstance(sol, sp.FiniteSet):
                zs |= set(sol)
            elif sol is None or sol != sp.EmptySet:
                num_roots = _numeric_zeros(gd, lo, hi)
                if len(num_roots) > 12:
                    raise InputError("f' s'annule une infinité de fois (fonction oscillante) : l'étude complète n'est pas tabulable ; utilisez la courbe.")
                zs |= set(num_roots)
                approx_rows.append(f"f'(x) = {L(gd)} = 0")
                approx_vals.extend(num_roots)
        pts = sorted(set(bounds2) | zs, key=lambda v: float(sp.N(v)) if v not in (oo, -oo) else (1e18 if v == oo else -1e18))
        zeros_all += list(zs)
        if k > 0:
            xcols.append("\\|"); dcols.append("\\|"); fcols.append("\\|")
        prev_sign = None
        for j, pt in enumerate(pts):
            # colonne point
            if pt in (oo, -oo):
                xs_ = _val_tex(pt)
                val = sp.limit(f, x, pt)
                fv = _val_tex(val)
                if val in (oo, -oo):
                    pass
                else:
                    horizontals.append((pt, val))
                limits_txt.append(f"\\lim_{{x\\to {_val_tex(pt)}}} f(x) = {fv}")
            elif (pt == a and I.left_open) or (pt == b and I.right_open):
                side = "+" if pt == a else "-"
                xs_ = f"{L(pt)}^{{{side}}}"
                val = sp.limit(f, x, pt, side)
                fv = _val_tex(val)
                limits_txt.append(f"\\lim_{{x\\to {L(pt)}^{side}}} f(x) = {fv}")
                if val in (oo, -oo) and pt not in verticals:
                    verticals.append(pt)
            else:
                xs_ = _fmt(pt)
                fv = _fmt(_nice(sp.simplify(f.subs(x, pt))))
            xcols.append(xs_)
            if pt in zs:
                dcols.append("0")
            elif pt in inner:
                dcols.append("\\|")
            else:
                dcols.append("")
            fcols.append(fv)
            if j < len(pts) - 1:
                lo, hi = pt, pts[j + 1]
                sm = _sample(lo, hi)
                dv = sp.N(d.subs(x, sm)) if not f.has(sp.Abs) else sp.N(sp.diff(_replace_abs(f, sm), x).subs(x, sm))
                sg = 1 if dv > 1e-12 else (-1 if dv < -1e-12 else 0)
                xcols.append(""); dcols.append("+" if sg > 0 else ("-" if sg < 0 else "0"))
                fcols.append("\\nearrow" if sg > 0 else ("\\searrow" if sg < 0 else "\\to"))
                if prev_sign is not None and sg != prev_sign and pt in (zs | inner) and pt not in (oo, -oo):
                    kind = "maximum" if prev_sign > 0 and sg < 0 else ("minimum" if prev_sign < 0 and sg > 0 else None)
                    if pt in inner and kind is None:
                        pass
                    elif kind:
                        extrema.append((kind, pt, _nice(sp.simplify(f.subs(x, pt))), pt in inner))
                prev_sign = sg
    if approx_rows:
        add(c, "Résolution numérique de f'(x) = 0",
            "\\begin{aligned} " + " \\\\ ".join(dict.fromkeys(approx_rows)) + " \\end{aligned} \\quad \\Rightarrow \\quad "
            + (",\\ ".join("x \\approx " + Lf(v, 4) for v in approx_vals[:6]) if approx_vals else "\\text{aucune solution : } f' \\text{ ne s'annule pas}"),
            "Cette équation n'a pas de solution exprimable avec les fonctions usuelles (équation transcendante) : on encadre la solution "
            "par dichotomie (précision 10⁻⁶). Le signe de f' entre ces valeurs est vérifié sur chaque intervalle.", weight=2.5)
    ncols = len(xcols)
    spec = "c|" + "c" * ncols
    table = ("\\begin{array}{" + spec + "} x & " + " & ".join(xcols) + " \\\\ \\hline f'(x) & " + " & ".join(dcols) +
             " \\\\ \\hline f(x) & " + " & ".join(fcols) + " \\end{array}")
    add(c, "Signe de f' et tableau de variations", table,
        "f' > 0 : f croissante (flèche montante) ; f' < 0 : f décroissante (flèche descendante). La double barre indique une valeur interdite (ou un point de raccord non dérivable).",
        "f'\\ge0 \\Rightarrow f\\nearrow \\qquad f'\\le0 \\Rightarrow f\\searrow", weight=4)
    if limits_txt:
        add(c, "Limites aux bornes", "\\begin{aligned} " + " \\\\ ".join(l_.replace("\\lim", "&\\lim", 1) for l_ in limits_txt) + " \\end{aligned}",
            "Calcul des limites aux bords de l'ensemble de définition.", weight=2.5)
    if extrema:
        add(c, "Extremums locaux", " \\quad ".join(_extremum_text(kind, pt, v, ang) for kind, pt, v, ang in extrema),
            "Un extremum local apparaît quand f' change de signe.", weight=2)
    else:
        add(c, "Extremums locaux", "\\text{aucun extremum local}", "f' ne change pas de signe.", weight=1)
    # asymptotes
    asy = []
    for v in verticals:
        asy.append(f"x = {L(v)}\\ \\text{{(verticale)}}")
    for pt, val in horizontals:
        asy.append(f"y = {L(val)}\\ \\text{{(horizontale en }} {_val_tex(pt)}\\text{{)}}")
    for pt in (oo, -oo):
        if any(pt == i.end or pt == i.start for i in ivs):
            try:
                a_ = sp.limit(f / x, x, pt)
                if a_.is_finite and a_ != 0:
                    b_ = sp.limit(f - a_ * x, x, pt)
                    if b_.is_finite:
                        asy.append(f"y = {L(sp.simplify(a_ * x + b_))}\\ \\text{{(oblique en }} {_val_tex(pt)}\\text{{)}}")
            except Exception:  # noqa: BLE001
                pass
    add(c, "Asymptotes", " \\;;\\; ".join(asy) if asy else "\\text{aucune asymptote}",
        "Verticale : limite infinie en un point fini. Horizontale : limite finie en ±∞. Oblique : f(x) − (ax + b) → 0 avec a = lim f(x)/x.",
        weight=2)
    # convexité
    if not f.has(sp.Abs):
        try:
            d2 = sp.simplify(sp.diff(f, x, 2))
            sols = sp.solveset(sp.Eq(d2, 0), x, dom)
            lines = [f"f''(x) = {L(sp.factor(d2))}"]
            infl = []
            if isinstance(sols, sp.FiniteSet):
                for r in sols:
                    lo_, hi_ = sp.N(d2.subs(x, r - sp.Rational(1, 100))), sp.N(d2.subs(x, r + sp.Rational(1, 100)))
                    if lo_ * hi_ < 0:
                        infl.append(r)
            add(c, "Convexité et points d'inflexion", " \\\\ ".join(lines) + (" \\\\ \\text{inflexion en } x = " + ", ".join(L(r) for r in infl) if infl else " \\\\ \\text{pas de point d'inflexion}"),
                "f'' > 0 : f convexe (courbe au-dessus de ses tangentes) ; f'' < 0 : f concave. Un point d'inflexion est un point où f'' s'annule en changeant de signe.", weight=1.5)
        except Exception:  # noqa: BLE001
            pass
    else:
        add(c, "Points anguleux", ", ".join(f"x = {L(r)}" for r in _abs_breaks(f)),
            "Aux points de raccord, comparer les nombres dérivés à gauche et à droite (voir « Dérivabilité et points anguleux »).", weight=1)
    ext_txt = ",\\ ".join("f(" + _fmt(pt) + ")" + ("\\approx " if sp.sympify(v).has(sp.Float) else "=") + _fmt(v) for _, pt, v, _a in extrema)
    return conclude(c, "D_f = " + S_(dom) + (";\\ \\text{extremums : }" + ext_txt if extrema else ""))
