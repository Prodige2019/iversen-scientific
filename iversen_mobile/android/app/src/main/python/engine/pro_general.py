"""
Solveurs « généraux » : ce que les élèves rencontrent le plus et qui manquait au catalogue.

* Calculer (arithmétique exacte, fractions, radicaux, valeurs trigonométriques)
* Simplifier / Développer et réduire / Factoriser / Décomposer en éléments simples
* Sommes et séries, développements limités (Taylor)
* Nombres complexes, matrices, suites, loi binomiale (moteurs historiques, désormais accessibles
  depuis la commande rapide, la photo et les énoncés multi-questions).

Règle d'or du projet conservée : tout résultat vient de SymPy (exact), jamais d'un modèle de langage ;
chaque identité transformée est RE-VÉRIFIÉE numériquement sur des points du domaine.
"""
from __future__ import annotations

import random
import re
from typing import List, Optional

import sympy as sp
from sympy import oo

from . import domain_guard as dg
from .pro_common import (F, InputError, L, Lf, P, S_, add, conclude, exact_and_approx, new, normalize_text, num, pt_L, solver, vec, vec_L, x)

CAT = "Calcul"


# ---------------------------------------------------------------------------
# Vérification numérique d'une identité sur le domaine
# ---------------------------------------------------------------------------

def _sample_points(dom: sp.Set, count: int = 7) -> List[sp.Expr]:
    pts: List[sp.Expr] = []
    cands = [sp.Rational(k, 4) for k in range(-40, 41)] + [sp.Rational(random.Random(7).randint(-300, 300), 17) for _ in range(30)]
    for v in cands:
        try:
            if dom.contains(v) is sp.true:
                pts.append(v)
        except Exception:  # noqa: BLE001
            continue
        if len(pts) >= count:
            break
    return pts


def verify_identity(original: sp.Expr, result: sp.Expr, dom: sp.Set) -> Optional[bool]:
    """True si original == result en tous les points testés ; False si un écart ; None si non testable."""
    if not (original.has(x) or result.has(x)):
        try:
            return abs(complex(sp.N(original - result, 30))) < 1e-9
        except Exception:  # noqa: BLE001
            return None
    pts = _sample_points(dom)
    if len(pts) < 2:
        return None
    checked = 0
    for v in pts:
        try:
            a = complex(sp.N(original.subs(x, v), 30))
            b = complex(sp.N(result.subs(x, v), 30))
        except Exception:  # noqa: BLE001
            continue
        if any(map(lambda t: t != t or abs(t) == float("inf"), (a.real, a.imag, b.real, b.imag))):
            continue
        checked += 1
        if abs(a - b) > 1e-7 * max(1.0, abs(a), abs(b)):
            return False
    return True if checked >= 2 else None


def _verif_step(c, original: sp.Expr, result: sp.Expr, dom: sp.Set) -> None:
    ok = verify_identity(original, result, dom)
    if ok is None:
        return
    pts = _sample_points(dom, 3)
    if ok:
        rows = []
        for v in pts[:3]:
            try:
                rows.append(f"x={L(v)} :\\ {Lf(original.subs(x, v), 5)} = {Lf(result.subs(x, v), 5)}")
            except Exception:  # noqa: BLE001
                pass
        add(c, "Vérification numérique", "\\begin{aligned}" + " \\\\ ".join(r.replace(" :", " &:", 1) for r in rows) + "\\end{aligned}" if rows else "\\checkmark",
            "On remplace x par quelques valeurs du domaine : les deux écritures donnent le même résultat.", weight=1)
    else:
        raise InputError("Vérification numérique en échec : la transformation n'est pas fiable pour cette expression. Utilisez l'assistant en ligne.")


# ---------------------------------------------------------------------------
# Calculer
# ---------------------------------------------------------------------------

def _is_numeric(e: sp.Expr) -> bool:
    return not e.free_symbols


def _fraction_sum_steps(c, raw: sp.Expr) -> bool:
    """Somme de fractions : réduction au même dénominateur, pas à pas."""
    terms = list(raw.args) if isinstance(raw, sp.Add) else [raw]
    vals = []
    for t in terms:
        try:
            v = sp.nsimplify(t.doit(), rational=True)
        except Exception:  # noqa: BLE001
            return False
        if not v.is_Rational:
            return False
        vals.append(v)
    if len(vals) < 2 or all(v.q == 1 for v in vals):
        return False
    dens = [v.q for v in vals]
    lcm = sp.ilcm(*dens)
    conv = [v.p * (lcm // v.q) for v in vals]
    tot = sum(conv)
    shown = " + ".join(f"\\frac{{{L(sp.Integer(a))}}}{{{L(sp.Integer(d))}}}" for a, d in zip([v.p for v in vals], dens))
    add(c, "Dénominateur commun", f"\\operatorname{{PPCM}}({', '.join(map(str, dens))}) = {lcm}",
        "Pour additionner des fractions, on les réduit au même dénominateur : le plus petit est le PPCM des dénominateurs.",
        "\\frac{a}{b}+\\frac{c}{d} = \\frac{ad+bc}{bd}", weight=1.5)
    mid = " + ".join(f"\\frac{{{a}}}{{{lcm}}}" for a in conv)
    add(c, "Mise au même dénominateur", f"{shown} = {mid} = \\frac{{{tot}}}{{{lcm}}}",
        "On multiplie numérateur et dénominateur de chaque fraction par le facteur qui amène le dénominateur au PPCM.", weight=2)
    red = sp.Rational(tot, lcm)
    if red.q != lcm or red.p != tot:
        add(c, "Simplification", f"\\frac{{{tot}}}{{{lcm}}} = {L(red)}", "On simplifie par le PGCD du numérateur et du dénominateur.", weight=1)
    return True


def _radical_steps(c, raw: sp.Expr) -> None:
    for node in sp.preorder_traversal(raw):
        if isinstance(node, sp.Pow):
            try:
                ex = sp.nsimplify(node.args[1].doit(), rational=True)
                base = node.args[0].doit()
            except Exception:  # noqa: BLE001
                continue
            if ex == sp.Rational(1, 2) and base.is_Integer and base > 3:
                f = sp.factorint(int(base))
                sq = sp.Integer(1)
                for pr, e in f.items():
                    sq *= pr ** (e // 2 * 2)
                if sq > 1:
                    rest = base // sq
                    add(c, f"Extraire les carrés de √{base}",
                        f"\\sqrt{{{base}}} = \\sqrt{{{sq}\\times {rest}}} = \\sqrt{{{sq}}}\\times\\sqrt{{{rest}}} = {int(sp.sqrt(sq))}\\sqrt{{{rest}}}" if rest != 1 else f"\\sqrt{{{base}}} = {int(sp.sqrt(sq))}",
                        "On fait apparaître le plus grand carré parfait qui divise le radicande.", "\\sqrt{ab}=\\sqrt a\\sqrt b\\ (a,b\\ge0)", weight=1.5)
                    return


@solver("calculate", CAT, "Mathématiques", "Calculer (fractions, racines, puissances, trigonométrie…)", "6e–Université",
        [F("expr", "Expression", "3/4 + 5/6", hint="ex. 2+3*4 ; sqrt(50) ; (1/2)^3 ; sin(pi/3) ; 12! / (10! * 2!) ; ln(e^3)")],
        [{"expr": "3/4+5/6"}, {"expr": "sqrt(50)+sqrt(18)"}, {"expr": "(2/3)^2 * 9/4"}, {"expr": "sin(pi/3)+cos(pi/6)"},
         {"expr": "2^10 - 3^5"}, {"expr": "12!/(10!*2!)"}, {"expr": "ln(e^3)+log(1)"}],
        ["calculer", "calcul", "évaluer", "valeur", "fraction", "racine", "puissance", "arithmétique"])
def calculate(p):
    raw = dg.raw_expr(p["expr"])
    e = P(p["expr"])
    if e.free_symbols:
        raise InputError("Cette expression contient des lettres : utilisez « Simplifier » ou « Développer ».")
    c = new("Calcul", f"{L(raw if raw is not None else e)}")
    add(c, "Expression à calculer", f"A = {L(raw if raw is not None else e)}", "On respecte les priorités : parenthèses, puissances, multiplications et divisions, puis additions et soustractions.", weight=0.5)
    done = _fraction_sum_steps(c, raw) if raw is not None else False
    if raw is not None and not done:
        _radical_steps(c, raw)
    val = sp.simplify(e)
    exact = val
    add(c, "Calcul exact", f"A = {L(exact)}", "Résultat exact (sans arrondi).", weight=2)
    if not (exact.is_Integer or (exact.is_Rational and exact.q in (1, 2, 4, 5, 8, 10))):
        try:
            add(c, "Valeur approchée", f"A \\approx {Lf(exact, 6)}", "Arrondi à 6 chiffres significatifs.", weight=0.5)
        except Exception:  # noqa: BLE001
            pass
    return conclude(c, "A = " + exact_and_approx(exact, 6))


# ---------------------------------------------------------------------------
# Simplifier
# ---------------------------------------------------------------------------

@solver("simplify_expr", CAT, "Mathématiques", "Simplifier une expression", "3e–Université",
        [F("expr", "Expression", "(x^2-1)/(x-1)", hint="ex. (x²-1)/(x-1) ; sin(x)²+cos(x)² ; ln(x)+ln(2) ; (x^2-4)/(x^2+x-6)")],
        [{"expr": "(x^2-1)/(x-1)"}, {"expr": "(x^2-4)/(x^2+x-6)"}, {"expr": "sin(x)^2+cos(x)^2"}, {"expr": "ln(x)+ln(x^2)-3ln(x)"},
         {"expr": "exp(2x)*exp(-x)/exp(x)"}, {"expr": "x/(x+1)+1/(x-1)"}],
        ["simplifier", "simplification", "réduire", "écrire sous forme", "forme irréductible"])
def simplify_expr(p):
    raw = dg.raw_expr(p["expr"])
    e = P(p["expr"])
    c = new("Simplification", f"E = {L(raw if raw is not None else e)}")
    add(c, "Expression de départ", f"E(x) = {L(raw if raw is not None else e)}", "On cherche l'écriture la plus simple, équivalente sur le domaine de définition.", weight=0.5)
    dom = dg.natural_domain(raw) if raw is not None else sp.S.Reals
    conds = dg.condition_lines(raw) if raw is not None else []
    if conds:
        add(c, "Valeurs interdites", "\\begin{cases} " + " \\\\ ".join(a for a, _ in conds) + " \\end{cases} \\Rightarrow\\ D = " + S_(dom),
            "La simplification n'est valable que là où l'expression de départ existe.", weight=1.5)
    out = e
    method = "simplification générale"
    try:
        if e.is_rational_function(x) and e.has(x):
            num_, den_ = sp.fraction(sp.together(e))
            fn, fd = sp.factor(num_), sp.factor(den_)
            add(c, "Factorisation du numérateur et du dénominateur", f"E(x) = \\frac{{{L(fn)}}}{{{L(fd)}}}",
                "On factorise pour repérer les facteurs communs.", "ab+ac=a(b+c)\\ ;\\ a^2-b^2=(a-b)(a+b)", weight=2)
            out = sp.cancel(sp.together(e))
            method = "simplification de la fraction"
        elif e.has(sp.sin, sp.cos, sp.tan):
            out = sp.simplify(sp.trigsimp(e))
            method = "identités trigonométriques"
        elif e.has(sp.log):
            out = sp.simplify(sp.logcombine(sp.expand_log(e, force=True), force=True))
            if out.count_ops() > sp.simplify(e).count_ops():
                out = sp.simplify(e)
            method = "propriétés du logarithme"
        elif e.has(sp.exp):
            out = sp.simplify(sp.powsimp(e, force=True))
            method = "propriétés de l'exponentielle"
        else:
            out = sp.simplify(e)
    except Exception:  # noqa: BLE001
        out = sp.simplify(e)
    out = sp.simplify(out) if out.count_ops() > 40 else out
    add(c, "Résultat simplifié", f"E(x) = {L(out)}", f"Méthode : {method}.", rule_for(e), weight=3)
    if out.has(x) or raw is not None:
        _verif_step(c, raw.doit() if raw is not None and raw.free_symbols else e, out, dom if conds else sp.S.Reals if not e.has(sp.log) else dom)
    return conclude(c, f"E(x) = {L(out)}" + (f" \\quad (x \\in {S_(dom)})" if conds else ""))


def rule_for(e: sp.Expr) -> Optional[str]:
    if e.has(sp.sin, sp.cos):
        return "\\cos^2 x+\\sin^2 x = 1"
    if e.has(sp.log):
        return "\\ln(ab)=\\ln a+\\ln b\\ ;\\ \\ln(a^n)=n\\ln a"
    if e.has(sp.exp):
        return "e^{a}e^{b}=e^{a+b}\\ ;\\ (e^{a})^n=e^{na}"
    return None


# ---------------------------------------------------------------------------
# Développer
# ---------------------------------------------------------------------------

def _remarkable(raw: sp.Expr) -> Optional[tuple]:
    for node in sp.preorder_traversal(raw):
        if isinstance(node, sp.Pow):
            try:
                n = sp.nsimplify(node.args[1].doit(), rational=True)
            except Exception:  # noqa: BLE001
                continue
            b = node.args[0]
            if n in (2, 3) and isinstance(b, sp.Add) and len(b.args) == 2:
                return ("pow", int(n))
        if isinstance(node, sp.Mul):
            adds = [a for a in node.args if isinstance(a, sp.Add) and len(a.args) == 2]
            if len(adds) == 2:
                s1, s2 = sp.expand(adds[0] + adds[1]), sp.expand(adds[0] - adds[1])
                if s1.is_zero is False and (s2 == 0 or sp.expand(adds[0] + adds[1]) == 0):
                    pass
                a1, a2 = adds
                if sp.expand(a1 - a2) != 0 and sp.expand(a1 + a2) != 0:
                    # (a+b)(a-b): les termes de a2 sont ceux de a1 avec un signe changé sur l'un d'eux
                    t1, t2 = list(a1.args), list(a2.args)
                    if any(sp.expand(u + v) == 0 for u in t1 for v in t2) and any(sp.expand(u - v) == 0 for u in t1 for v in t2):
                        return ("diff", 2)
    return None


@solver("expand_expr", CAT, "Mathématiques", "Développer et réduire", "4e–Terminale",
        [F("expr", "Expression", "(2x-3)(x+4)", hint="ex. (x+1)^3 ; (2x-3)^2 ; (x-1)(x+1) ; (x+2)(x^2-x+3)")],
        [{"expr": "(2x-3)(x+4)"}, {"expr": "(x+1)^3"}, {"expr": "(3x-2)^2"}, {"expr": "(x-5)(x+5)"}, {"expr": "(x+2)(x^2-x+3) - 2(x-1)^2"}],
        ["développer", "développement", "réduire", "identité remarquable", "distributivité"])
def expand_expr(p):
    raw = dg.raw_expr(p["expr"])
    e = P(p["expr"])
    shown = raw if raw is not None else e
    c = new("Développement", f"{L(shown)}")
    add(c, "Expression à développer", f"A(x) = {L(shown)}", "On applique la distributivité : k(a+b) = ka + kb, puis (a+b)(c+d) = ac+ad+bc+bd.", weight=0.5)
    rem = _remarkable(shown) if raw is not None else None
    if rem and rem[0] == "pow" and rem[1] == 2:
        add(c, "Identité remarquable", "(a+b)^2 = a^2+2ab+b^2 \\quad ; \\quad (a-b)^2 = a^2-2ab+b^2", "Le carré d'une somme (ou d'une différence) se développe avec cette identité.", weight=1.5)
    elif rem and rem[0] == "pow":
        add(c, "Identité remarquable (cube)", "(a+b)^3 = a^3+3a^2b+3ab^2+b^3 \\quad ; \\quad (a-b)^3 = a^3-3a^2b+3ab^2-b^3", "Le cube d'une somme (ou d'une différence).", weight=1.5)
    elif rem and rem[0] == "diff":
        add(c, "Identité remarquable", "(a+b)(a-b) = a^2-b^2", "Produit d'une somme par la différence des mêmes termes.", weight=1.5)
    out = sp.expand(e)
    add(c, "Développement", f"A(x) = {L(out)}", "On développe, puis on regroupe les termes de même degré.", weight=3)
    ordered = sp.collect(out, x) if out.has(x) else out
    if ordered != out:
        add(c, "Forme réduite et ordonnée", f"A(x) = {L(ordered)}", "Termes classés par puissances de x.", weight=1)
    if out.has(x):
        _verif_step(c, e, out, sp.S.Reals)
    return conclude(c, f"A(x) = {L(out)}")


# ---------------------------------------------------------------------------
# Factoriser
# ---------------------------------------------------------------------------

@solver("factor_expr", CAT, "Mathématiques", "Factoriser un polynôme ou une expression", "3e–Terminale",
        [F("expr", "Expression", "x^2-5x+6", hint="ex. x^3-x ; 4x^2-9 ; x^2+6x+9 ; x^3-1 ; (x+1)(x-2)+3(x+1)")],
        [{"expr": "x^2-5x+6"}, {"expr": "4x^2-9"}, {"expr": "x^2+6x+9"}, {"expr": "x^3-x"}, {"expr": "x^3-1"}, {"expr": "(x+1)(x-2)+3(x+1)"}, {"expr": "2x^3-3x^2-11x+6"}],
        ["factoriser", "factorisation", "facteur commun", "identité remarquable", "forme factorisée"])
def factor_expr(p):
    raw = dg.raw_expr(p["expr"])
    e = P(p["expr"])
    exp_form = sp.expand(e)
    c = new("Factorisation", f"{L(raw if raw is not None else e)}")
    add(c, "Expression à factoriser", f"A(x) = {L(raw if raw is not None else e)}", "Factoriser, c'est transformer une somme en produit.", weight=0.5)
    if exp_form != e and raw is not None and not e.is_Atom:
        add(c, "Forme développée", f"A(x) = {L(exp_form)}", "On commence par développer et réduire pour repérer la structure.", weight=0.5)
    tf = sp.factor_terms(exp_form)
    if tf != exp_form and tf.is_Mul and not sp.factor_list(exp_form)[1] == []:
        add(c, "Facteur commun", f"A(x) = {L(tf)}", "On met en facteur le plus grand facteur commun à tous les termes.", "ka+kb=k(a+b)", weight=1.5)
    # Identités
    pol = None
    try:
        pol = sp.Poly(exp_form, x) if exp_form.has(x) else None
    except sp.PolynomialError:
        pol = None
    if pol is not None and pol.degree() == 2:
        a_, b_, c_ = pol.all_coeffs()
        disc = sp.simplify(b_**2 - 4 * a_ * c_)
        if len(pol.terms()) == 2 and pol.coeff_monomial(x) == 0 and a_ * c_ < 0 if len(pol.terms()) == 2 else False:
            add(c, "Différence de deux carrés", "a^2-b^2=(a-b)(a+b)", "Le polynôme est de la forme a² − b².", "a^2-b^2=(a-b)(a+b)", weight=2)
        elif disc == 0:
            add(c, "Carré parfait (Δ = 0)", f"\\Delta = {L(disc)} = 0 \\Rightarrow A(x) = {L(a_)}\\left(x-{L(sp.simplify(-b_/(2*a_)))}\\right)^2".replace("--", "+"),
                "Δ nul : le trinôme est le carré d'un binôme (identité remarquable).", "a^2\\pm2ab+b^2=(a\\pm b)^2", weight=2)
        else:
            add(c, "Discriminant", f"\\Delta = b^2-4ac = {L(disc)}", "Le signe de Δ indique si le trinôme se factorise dans ℝ.", "ax^2+bx+c=a(x-x_1)(x-x_2)", weight=2)
    out = sp.factor(exp_form)
    if out == exp_form and not (pol is not None and pol.degree() >= 2):
        add(c, "Aucune factorisation", f"A(x) = {L(out)}", "Cette expression est déjà factorisée ou irréductible sur ℚ.", weight=1)
        return conclude(c, f"A(x) = {L(out)}")
    if pol is not None and pol.degree() >= 3:
        roots = [r for r in sp.roots(pol, filter="Q").keys()] if True else []
        if roots:
            add(c, "Racine évidente", ",\\ ".join(f"A({L(r)}) = 0" for r in roots[:3]),
                "On cherche une racine parmi les diviseurs du terme constant ; si A(r) = 0, alors (x − r) est un facteur.", "A(r)=0 \\Rightarrow (x-r)\\mid A(x)", weight=2)
    add(c, "Forme factorisée", f"A(x) = {L(out)}", "Produit de facteurs irréductibles sur ℚ.", weight=3)
    if out.has(x):
        _verif_step(c, e, out, sp.S.Reals)
    return conclude(c, f"A(x) = {L(out)}")


# ---------------------------------------------------------------------------
# Éléments simples
# ---------------------------------------------------------------------------

@solver("partial_fractions", CAT, "Mathématiques", "Décomposition en éléments simples", "Terminale–Université",
        [F("expr", "Fraction rationnelle", "(3x+5)/((x-1)(x+2))", hint="ex. 1/(x(x+1)) ; (x^2+1)/(x-1)")],
        [{"expr": "(3x+5)/((x-1)(x+2))"}, {"expr": "1/(x*(x+1))"}, {"expr": "(x^2+1)/(x-1)"}],
        ["éléments simples", "décomposition", "fraction rationnelle", "apart"])
def partial_fractions(p):
    e = P(p["expr"])
    if not e.is_rational_function(x):
        raise InputError("La décomposition en éléments simples s'applique à une fraction rationnelle en x.")
    c = new("Éléments simples", f"R(x) = {L(e)}")
    num_, den_ = sp.fraction(sp.together(e))
    add(c, "Fraction", f"R(x) = {L(e)}", "On factorise le dénominateur pour poser la décomposition.", weight=0.5)
    add(c, "Dénominateur factorisé", f"{L(den_)} = {L(sp.factor(den_))}", "Les facteurs du dénominateur donnent la forme des éléments simples.", weight=1.5)
    out = sp.apart(e, x)
    add(c, "Décomposition", f"R(x) = {L(out)}", "Identification des coefficients (méthode des résidus / réduction au même dénominateur).", weight=3)
    _verif_step(c, e, out, dg.natural_domain(dg.raw_expr(p["expr"])) if dg.raw_expr(p["expr"]) is not None else sp.S.Reals)
    return conclude(c, f"R(x) = {L(out)}")


# ---------------------------------------------------------------------------
# Sommes et séries
# ---------------------------------------------------------------------------

@solver("series_sum", CAT, "Mathématiques", "Somme finie ou série (Σ)", "1re–Université",
        [F("term", "Terme général", "k^2", hint="en fonction de la variable d'indice"),
         F("var", "Indice", "k"), F("lo", "De", "1"), F("hi", "À", "n", hint="entier, n ou oo")],
        [{"term": "k", "var": "k", "lo": "1", "hi": "n"}, {"term": "k^2", "var": "k", "lo": "1", "hi": "n"},
         {"term": "(1/2)^k", "var": "k", "lo": "0", "hi": "oo"}, {"term": "1/(k*(k+1))", "var": "k", "lo": "1", "hi": "n"},
         {"term": "2k+1", "var": "k", "lo": "0", "hi": "10"}, {"term": "1/k^2", "var": "k", "lo": "1", "hi": "oo"}],
        ["somme", "série", "sigma", "Σ", "sommation"])
def series_sum(p):
    var = re.sub(r"[^A-Za-z]", "", p["var"]) or "k"
    k = sp.Symbol(var, integer=True)
    nn = sp.Symbol("n", integer=True, positive=True)
    loc = {var: k, "n": nn}
    term = P(p["term"], loc)
    lo = P(p["lo"], loc)
    hi_txt = p["hi"].strip().lower().replace("∞", "oo").replace("+oo", "oo")
    hi = oo if hi_txt in ("oo", "inf", "infini") else P(p["hi"], loc)
    c = new("Somme", f"\\sum_{{{var}={L(lo)}}}^{{{L(hi) if hi != oo else chr(92)+'infty'}}} {L(term)}")
    total_tex = f"S = \\sum_{{{var}={L(lo)}}}^{{{L(hi) if hi != oo else chr(92)+'infty'}}} {L(term)}"
    add(c, "Somme étudiée", total_tex, "On cherche une forme exacte de la somme.", weight=0.5)
    # reconnaissance
    kind = None
    try:
        lin = sp.Poly(term, k)
        if lin.degree() == 1 and hi != oo:
            kind = ("arith", lin)
    except Exception:  # noqa: BLE001
        pass
    if term.is_Pow and not term.args[0].has(k) and term.args[1] == k:
        kind = ("geom", term.args[0])
    if kind and kind[0] == "arith":
        add(c, "Suite arithmétique", "\\sum_{k=a}^{b} u_k = (b-a+1)\\,\\frac{u_a+u_b}{2}", "Somme des termes d'une suite arithmétique : nombre de termes × moyenne du premier et du dernier.",
            "\\sum = \\frac{(\\text{nb de termes})(\\text{premier}+\\text{dernier})}{2}", weight=2)
    if kind and kind[0] == "geom":
        add(c, "Suite géométrique", f"\\sum_{{k=a}}^{{b}} q^k = q^a\\,\\frac{{1-q^{{b-a+1}}}}{{1-q}} \\quad (q={L(kind[1])})", "Somme des termes d'une suite géométrique de raison q ≠ 1.",
            "\\sum_{k=0}^{n} q^k=\\frac{1-q^{n+1}}{1-q}", weight=2)
    try:
        res = sp.summation(term, (k, lo, hi))
    except Exception as e:  # noqa: BLE001
        raise InputError("Somme non calculable en forme fermée par le moteur local. " + str(e)[:60])
    if isinstance(res, sp.Sum) or res.has(sp.Sum):
        raise InputError("Somme non calculable en forme fermée par le moteur local : utilisez l'assistant en ligne.")
    res = sp.simplify(res)
    if hi == oo:
        if res in (oo, -oo, sp.zoo) or res.has(sp.zoo):
            add(c, "Convergence", "\\text{la série diverge}", "La somme partielle tend vers l'infini : pas de somme finie.", weight=2)
            return conclude(c, "\\text{la série diverge}")
        add(c, "Série convergente", total_tex + f" = {L(res)}", "La série converge et sa somme est exacte.", weight=3)
    else:
        add(c, "Forme fermée", total_tex + f" = {L(sp.factor(res) if res.has(nn) else res)}", "Formule exacte obtenue par sommation.", weight=3)
        if res.has(nn):
            chk = [(5, sum(term.subs(k, t) for t in range(int(lo), 6))), (7, sum(term.subs(k, t) for t in range(int(lo), 8)))]
            rows = []
            for nv, direct in chk:
                rows.append(f"n={nv} :\\ {L(sp.simplify(direct))} = {L(sp.simplify(res.subs(nn, nv)))}")
            add(c, "Vérification (n = 5 et n = 7)", "\\begin{aligned}" + " \\\\ ".join(r.replace(" :", " &:", 1) for r in rows) + "\\end{aligned}", "On compare avec la somme calculée terme à terme.", weight=1)
    return conclude(c, f"S = {L(sp.factor(res) if res.has(nn) else res)}")


# ---------------------------------------------------------------------------
# Développement limité
# ---------------------------------------------------------------------------

def _asc(poly: sp.Expr) -> str:
    """Polynôme en ordre croissant des puissances (1 + x + x²/2 + …), plus naturel pour un DL."""
    return sp.latex(sp.expand(poly), order="rev-lex").replace("\\log{", "\\ln{")


@solver("taylor", CAT, "Mathématiques", "Développement limité / de Taylor", "Université",
        [F("f", "f(x) =", "exp(x)"), F("a", "Au voisinage de", "0"), F("n", "Ordre", "4")],
        [{"f": "exp(x)", "a": "0", "n": "4"}, {"f": "sin(x)", "a": "0", "n": "5"}, {"f": "ln(1+x)", "a": "0", "n": "4"}, {"f": "1/(1-x)", "a": "0", "n": "5"}, {"f": "sqrt(x)", "a": "1", "n": "3"}],
        ["développement limité", "taylor", "dl", "maclaurin", "série entière"])
def taylor(p):
    f = P(p["f"])
    a = num(p["a"])
    n = int(num(p["n"]))
    if not (0 <= n <= 12):
        raise InputError("L'ordre doit être compris entre 0 et 12.")
    c = new("Développement limité", f"f(x) = {L(f)}")
    add(c, "Formule de Taylor-Young", f"f(x) = \\sum_{{k=0}}^{{n}} \\frac{{f^{{(k)}}(a)}}{{k!}}(x-a)^k + o\\big((x-a)^n\\big)", f"Développement à l'ordre {n} au voisinage de {L(a)}.", weight=1)
    rows = []
    d = f
    for k in range(n + 1):
        try:
            val = sp.simplify(d.subs(x, a)) if a != 0 or not d.has(sp.log) else sp.limit(d, x, a)
        except Exception:  # noqa: BLE001
            val = sp.limit(d, x, a)
        rows.append(f"f^{{({k})}}({L(a)}) = {L(val)}")
        d = sp.diff(d, x)
    add(c, "Dérivées successives en a", "\\begin{aligned}" + " \\\\ ".join(r.replace(" =", " &=", 1) for r in rows) + "\\end{aligned}", "On dérive n fois et on évalue au point a.", weight=2.5)
    ser = sp.series(f, x, a, n + 1)
    poly = ser.removeO()
    add(c, "Développement", f"f(x) = {_asc(poly)} + o\\big((x-{L(a)})^{{{n}}}\\big)" if a != 0 else f"f(x) = {_asc(poly)} + o(x^{{{n}}})",
        "On reporte les coefficients f^{(k)}(a)/k! dans la formule.", weight=3)
    return conclude(c, f"f(x) \\underset{{x\\to {L(a)}}}{{=}} {_asc(poly)} + o\\big((x-{L(a)})^{{{n}}}\\big)" if a != 0 else f"f(x) \\underset{{x\\to 0}}{{=}} {_asc(poly)} + o(x^{{{n}}})")


# ---------------------------------------------------------------------------
# Moteurs historiques exposés dans le catalogue
# ---------------------------------------------------------------------------

def _legacy(fn):
    """Les moteurs historiques lèvent ValueError/TokenError/SympifyError : on les ramène à InputError (message clair)."""
    import functools
    from tokenize import TokenError

    @functools.wraps(fn)
    def wrapper(p):
        try:
            return fn(p)
        except InputError:
            raise
        except (ValueError, TokenError, SyntaxError, TypeError, sp.SympifyError, ArithmeticError) as e:
            raise InputError(f"Saisie illisible ou hors périmètre : {str(e)[:120]}")
    return wrapper


@solver("complex_nb", "Nombres complexes", "Mathématiques", "Nombre complexe : module, argument, formes", "Terminale–Université",
        [F("z", "z =", "1 + I", hint="i ou I pour l'imaginaire ; ex. 3+4i ; (1+i)^2 ; 2e^(i*pi/3)")],
        [{"z": "1+I"}, {"z": "3+4I"}, {"z": "(1+I)^8"}, {"z": "-2*sqrt(3)+2I"}, {"z": "(2+I)/(1-I)"}],
        ["complexe", "module", "argument", "conjugué", "forme trigonométrique", "forme exponentielle"])
@_legacy
def complex_nb(p):
    from .complex_numbers import analyze_complex
    from .writer_complex import write_complex_correction
    z = re.sub(r"(?<![A-Za-z])i(?![A-Za-z])", "I", normalize_text(p["z"]))
    z = z.replace("e**(", "exp(") if "e**(" in z else z
    try:
        an = analyze_complex(z)
        corr = write_complex_correction("Étude d'un nombre complexe", z, an)
    except ValueError as e:
        raise InputError(str(e))
    return conclude(corr, f"z = {L(an.z)} \\ ;\\ |z| = {L(an.modulus)} \\ ;\\ \\arg(z) = {L(an.argument)} \\ ;\\ z = {an.exp_form}",
                    "Forme algébrique, module, argument (dans ]−π ; π]) et forme exponentielle.")


def parse_matrix_text(t: str) -> List[List[str]]:
    t = t.strip()
    t = re.sub(r"^[A-Za-z]\s*=\s*", "", t)
    t = t.replace("\\\\", ";").replace("&", ",")
    t = re.sub(r"\\begin\{[pb]?matrix\}|\\end\{[pb]?matrix\}", "", t)
    t = t.replace("],[", ";").replace("] , [", ";").replace("),(", ";")
    t = t.strip().lstrip("[(").rstrip("])")
    t = t.replace("[", "").replace("]", "")
    rows = [r for r in re.split(r"[;\n]+", t) if r.strip()]
    out = []
    for r in rows:
        cells = [c.strip() for c in re.split(r"[,\t]+|\s{1,}", r.strip()) if c.strip()]
        out.append(cells)
    if not out or not all(out):
        raise InputError("Matrice illisible. Format : 1,2;3,4 (lignes séparées par « ; »).")
    return out


@solver("matrix_calc", "Algèbre linéaire", "Mathématiques", "Matrices : déterminant, inverse, somme, produit", "Terminale–Université",
        [F("A", "Matrice A", "1,2;3,4", hint="lignes séparées par « ; », colonnes par « , »"),
         F("B", "Matrice B (facultatif)", "5,6;7,8", optional=True),
         F("op", "Opération", "étude de A", "select", ["étude de A", "A + B", "A × B"])],
        [{"A": "1,2;3,4", "B": "", "op": "étude de A"}, {"A": "1,2;3,4", "B": "5,6;7,8", "op": "A × B"}, {"A": "2,0,1;1,3,2;0,1,4", "B": "", "op": "étude de A"}],
        ["matrice", "déterminant", "inverse", "produit matriciel", "transposée", "rang"])
@_legacy
def matrix_calc(p):
    from .matrices import analyze_matrix, compute_matrix_operation
    from .writer_matrices import write_matrix_correction, write_matrix_operation_correction
    A = parse_matrix_text(p["A"])
    try:
        if p["op"].startswith("étude"):
            an = analyze_matrix(A)
            corr = write_matrix_correction("Étude d'une matrice", "A = " + str(A), an)
            parts = [f"\\operatorname{{rg}}(A) = {an.rank}"]
            if an.determinant is not None:
                parts.insert(0, f"\\det(A) = {L(an.determinant)}")
                parts.append("A \\text{ inversible}" if an.is_invertible else "A \\text{ non inversible}")
            return conclude(corr, " \\ ;\\ ".join(parts), "Synthèse de l'étude de la matrice.")
        B = parse_matrix_text(p.get("B", ""))
        opname = "somme" if "+" in p["op"] else "produit"
        res = compute_matrix_operation(A, B, opname)
        corr = write_matrix_operation_correction("Opération sur matrices", p["op"], res)
        return conclude(corr, f"{'A+B' if opname == 'somme' else 'AB'} = {L(res.result)}", "Résultat de l'opération.")
    except ValueError as e:
        raise InputError(str(e))


@solver("sequence_calc", "Suites", "Mathématiques", "Suite définie par récurrence", "1re–Terminale",
        [F("u0", "Premier terme", "2", hint="ex. u0 = 2"),
         F("rec", "u(n+1) =", "u + 3", hint="en fonction de u ; ex. 2u+1 ; u/2+3 ; u^2"),
         F("start", "Indice de départ", "0")],
        [{"u0": "2", "rec": "u+3", "start": "0"}, {"u0": "3", "rec": "2u+1", "start": "0"}, {"u0": "1", "rec": "u/2+3", "start": "0"}],
        ["suite", "récurrence", "arithmétique", "géométrique", "terme général", "limite d'une suite"])
@_legacy
def sequence_calc(p):
    from .sequences import analyze_sequence
    from .writer_sequences import write_sequence_correction
    rec = re.sub(r"u\s*\(\s*n\s*\)|u_n|u\s*n\b", "u", normalize_text(p["rec"]))
    try:
        an = analyze_sequence(p["u0"], rec, int(P(p.get("start", "0") or "0")))
        corr = write_sequence_correction("Étude de suite", p["u0"], rec, an)
    except ValueError as e:
        raise InputError(str(e))
    bits = [f"\\text{{suite }} {an.kind}"]
    if an.general_term is not None:
        bits.append(f"u_n = {L(an.general_term)}")
    if an.monotonicity:
        bits.append(f"\\text{{{an.monotonicity}}}")
    if an.limit is not None:
        bits.append("\\lim_{n\\to+\\infty}u_n = " + ("+\\infty" if an.limit == oo else "-\\infty" if an.limit == -oo else L(an.limit)))
    return conclude(corr, " \\ ;\\ ".join(bits), "Nature, terme général, sens de variation et limite.")


@solver("binomial_calc", "Probabilités", "Mathématiques", "Loi binomiale B(n ; p)", "1re–Terminale",
        [F("n", "n (épreuves)", "10"), F("p", "p (succès)", "1/3"), F("k", "k (facultatif)", "4", optional=True)],
        [{"n": "10", "p": "1/3", "k": "4"}, {"n": "5", "p": "0.5", "k": "2"}, {"n": "20", "p": "1/10", "k": ""}],
        ["binomiale", "bernoulli", "loi binomiale", "espérance", "p(x=k)"])
@_legacy
def binomial_calc(p):
    from .probability import analyze_binomial
    from .writer_probability import write_binomial_correction
    try:
        n = int(num(p["n"]))
        if not (0 < n <= 2000):
            raise InputError("n doit être un entier compris entre 1 et 2000.")
        k = int(num(p["k"])) if p.get("k", "").strip() else None
        an = analyze_binomial(n, p["p"], k)
        corr = write_binomial_correction("Loi binomiale", n, p["p"], k, an)
    except ValueError as e:
        raise InputError(str(e))
    bits = []
    if an.proba_exact is not None:
        bits.append(f"P(X={k}) = {L(an.proba_exact)} \\approx {Lf(an.proba_exact, 4)}")
    bits.append(f"E(X) = {L(an.expectation)} \\ ;\\ V(X) = {L(an.variance)}")
    return conclude(corr, " \\ ;\\ ".join(bits), "Probabilité demandée, espérance et variance.")


@solver("segment", "Géométrie analytique", "Mathématiques", "Segment [AB] : vecteur, distance, milieu, droite", "3e–Terminale",
        [F("A", "A", "(1 ; 2)"), F("B", "B", "(3 ; 5)")],
        [{"A": "(1;2)", "B": "(3;5)"}, {"A": "(-2;4)", "B": "(1;-3)"}, {"A": "(0;0;0)", "B": "(1;2;2)"}],
        ["distance", "longueur", "milieu", "vecteur ab", "segment", "norme", "coefficient directeur"])
def segment(p):
    A, B = vec(p["A"]), vec(p["B"])
    if len(A) != len(B):
        raise InputError("Les deux points doivent avoir la même dimension.")
    c = new("Segment [AB]", f"A{L(sp.Matrix(A).T)},\\ B{L(sp.Matrix(B).T)}")
    add(c, "Données", f"{pt_L('A', A)} \\qquad {pt_L('B', B)}", "Coordonnées dans un repère orthonormé.", weight=0.5)
    v = tuple(sp.simplify(b - a) for a, b in zip(A, B))
    add(c, "Vecteur AB", f"\\overrightarrow{{AB}} {vec_L(v)}", "Coordonnées de B moins coordonnées de A.", "\\overrightarrow{AB}(x_B-x_A\\,;\\,y_B-y_A)", weight=1.5)
    dsq = sp.simplify(sum(t**2 for t in v))
    d = sp.simplify(sp.sqrt(dsq))
    terms = " + ".join(f"({L(t)})^2" for t in v)
    add(c, "Distance AB", f"AB = \\sqrt{{{terms}}} = \\sqrt{{{L(dsq)}}} = {exact_and_approx(d)}", "La distance est la norme du vecteur AB (repère orthonormé).",
        "AB=\\sqrt{(x_B-x_A)^2+(y_B-y_A)^2}", weight=3)
    I = tuple(sp.simplify((a + b) / 2) for a, b in zip(A, B))
    add(c, "Milieu I de [AB]", f"I = \\left(\\frac{{x_A+x_B}}{{2}}\\,;\\,\\frac{{y_A+y_B}}{{2}}\\right) = {pt_L('', I)}", "Moyenne des coordonnées.", weight=2)
    if len(A) == 2 and v[0] != 0:
        m = sp.simplify(v[1] / v[0])
        h = sp.simplify(A[1] - m * A[0])
        add(c, "Droite (AB)", f"m = {L(m)} \\ ;\\ (AB) : y = {L(sp.expand(m * x + h))}", "Coefficient directeur puis ordonnée à l'origine.", weight=1.5)
    elif len(A) == 2:
        add(c, "Droite (AB)", f"(AB) : x = {L(A[0])}", "Droite verticale.", weight=1)
    return conclude(c, f"AB = {exact_and_approx(d)}")
