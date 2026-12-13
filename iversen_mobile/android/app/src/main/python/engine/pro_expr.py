"""Calcul algébrique : développer, factoriser, simplifier, calculer (valeur exacte et approchée)."""
from __future__ import annotations

import re
from typing import Dict

import sympy as sp

from .pro_common import F, InputError, L, Lf, P, add, conclude, new, normalize_text, solver, x

CAT = "Calcul littéral et numérique"


def typed_latex(raw: str, fallback: str) -> str:
    """LaTeX d'un calcul numérique **tel que l'élève l'a écrit** (ordre et signes conservés).
    SymPy réordonne/évalue dès la lecture (√8+√50, (-1)·7) ; on reconstruit donc l'affichage à la main,
    uniquement pour les calculs numériques simples. Sinon : repli sur le LaTeX SymPy."""
    t = normalize_text(raw).replace(" ", "")
    if re.search(r"[A-Za-z]", re.sub(r"sqrt|pi", "", t)) or "|" in t:
        return fallback
    t = re.sub(r"(?<![\d.)])(\d+)/(\d+)(?![\d.(])", lambda m: f"\x00{m.group(1)},{m.group(2)}\x00", t)   # fractions entières

    def conv(u: str) -> str:
        out, i = "", 0
        while i < len(u):
            if u.startswith("sqrt(", i):
                depth, j = 1, i + 5
                while j < len(u) and depth:
                    depth += {"(": 1, ")": -1}.get(u[j], 0)
                    j += 1
                if depth:
                    raise ValueError
                out += "\\sqrt{" + conv(u[i + 5:j - 1]) + "}"
                i = j
            elif u.startswith("**", i) or u[i] == "^":
                k = i + (2 if u.startswith("**", i) else 1)
                m = re.match(r"\(?(-?\d+(?:\.\d+)?)\)?", u[k:])
                if not m:
                    raise ValueError
                out += "^{" + m.group(1) + "}"
                i = k + m.end()
            elif u.startswith("pi", i):
                out += "\\pi"
                i += 2
            elif u[i] == "*":
                out += " \\times "
                i += 1
            elif u[i] == "/":
                out += " \\div "
                i += 1
            elif u[i] in "+-":
                out += f" {u[i]} "
                i += 1
            else:
                out += u[i]
                i += 1
        return out

    try:
        res = conv(t)
        res = re.sub(r"\x00(\d+),(\d+)\x00", r"\\frac{\1}{\2}", res)
        return res.replace("  ", " ").strip().lstrip("+ ").strip()
    except ValueError:
        return fallback


def _check_equal(c, a: sp.Expr, b: sp.Expr) -> None:
    """Vérification numérique : l'élève peut contrôler que les deux écritures coïncident."""
    syms = sorted(a.free_symbols | b.free_symbols, key=lambda s: s.name)
    if not syms:
        return
    pts = [sp.Rational(3, 2), sp.Integer(2), sp.Rational(-7, 3)]
    rows = []
    for v in pts[:2]:
        sub = {s: v for s in syms}
        try:
            va, vb = sp.nsimplify(a.subs(sub)), sp.nsimplify(b.subs(sub))
            if va.has(sp.zoo, sp.nan) or vb.has(sp.zoo, sp.nan):
                continue
            ok = abs(complex(sp.N(va - vb))) < 1e-9
            mark = "\\checkmark" if ok else "\\times"
            rows.append(f"{', '.join(s.name for s in syms)} = {L(v)} : \\; {L(va)} = {L(vb)} \\; {mark}")
        except Exception:  # noqa: BLE001
            continue
    if rows:
        add(c, "Vérification numérique", "\\begin{aligned}" + " \\\\ ".join(r.replace(" : \\;", " &: \\;", 1) for r in rows) + "\\end{aligned}",
            "On remplace les lettres par des valeurs : les deux écritures doivent donner le même nombre.", weight=1)


def _identity_hint(e: sp.Expr) -> str:
    """Nom de l'identité remarquable reconnue dans une expression développée/factorisée."""
    x_ = sorted(e.free_symbols, key=lambda s: s.name)
    if len(x_) == 1:
        p = sp.Poly(sp.expand(e), x_[0])
        if p.degree() == 2:
            a, b, cc = p.all_coeffs()
            if b == 0 and a * cc < 0 and sp.sqrt(abs(a)).is_rational and sp.sqrt(abs(cc)).is_rational:
                return "a^2-b^2=(a-b)(a+b)"
            if b**2 - 4 * a * cc == 0:
                return "a^2\\pm 2ab+b^2=(a\\pm b)^2"
            return "ax^2+bx+c=a(x-x_1)(x-x_2)"
    return ""


@solver("expression_ops", CAT, "Mathématiques", "Développer, factoriser, simplifier, calculer", "6e–Terminale",
        [F("expr", "Expression", "(x+3)^2"), F("op", "Opération", "développer", "select", ["développer", "factoriser", "simplifier", "calculer"])],
        [{"expr": "(x+3)^2", "op": "développer"}, {"expr": "x^2-5x+6", "op": "factoriser"}, {"expr": "(x^2-1)/(x-1)", "op": "simplifier"},
         {"expr": "sqrt(50)+sqrt(8)", "op": "calculer"}, {"expr": "2^3*5-7", "op": "calculer"}],
        ["développer", "factoriser", "simplifier", "calculer", "identité remarquable", "racine carrée"])
def expression_ops(p):
    e = P(p["expr"])
    shown = typed_latex(p["expr"], L(e))          # écriture telle que saisie (√50 reste √50, 2³×5−7 reste 2³×5−7)
    op = p["op"]
    c = new(f"{op.capitalize()} une expression", shown)
    add(c, "Expression de départ", shown, "Expression à transformer.", weight=0.5)
    if op == "développer":
        r = sp.expand(e)
        hint = _identity_hint(r)
        add(c, "Développement", f"{L(e)} = {L(r)}", "On distribue chaque terme (k(a+b) = ka + kb, (a+b)(c+d) = ac+ad+bc+bd).",
            rule="(a+b)^2=a^2+2ab+b^2,\\ (a-b)^2=a^2-2ab+b^2,\\ (a-b)(a+b)=a^2-b^2", weight=3)
        res = r
    elif op == "factoriser":
        r = sp.factor(e)
        if r == e and not e.is_Mul:
            raise InputError("Cette expression est déjà factorisée (ou irréductible sur les rationnels).")
        hint = _identity_hint(e)
        add(c, "Factorisation", f"{L(e)} = {L(r)}",
            "On cherche un facteur commun, une identité remarquable ou les racines du trinôme.", rule=hint or None, weight=3)
        if e.free_symbols == {x} and sp.Poly(sp.expand(e), x).degree() == 2:
            a_, b_, c_ = sp.Poly(sp.expand(e), x).all_coeffs()
            disc = b_**2 - 4 * a_ * c_
            add(c, "Discriminant et racines", f"\\Delta = {L(disc)}" + (f",\\quad x_1,x_2 = {L(sp.solve(e, x)[0])},\\ {L(sp.solve(e, x)[-1])}" if disc >= 0 else ""),
                "Les racines donnent la forme factorisée a(x − x₁)(x − x₂).", weight=1)
        res = r
    elif op == "simplifier":
        r = sp.factor(sp.simplify(e))
        num_, den_ = sp.fraction(sp.together(e))
        if den_ != 1 and den_.has(*e.free_symbols):
            forb = sp.solve(den_, sorted(e.free_symbols, key=lambda s: s.name)[0]) if len(e.free_symbols) == 1 else []
            add(c, "Valeurs interdites", f"{L(den_)} \\neq 0" + (f" \\iff x \\notin \\left\\{{ {', '.join(L(v) for v in forb)} \\right\\}}" if forb else ""),
                "On repère d'abord ce qui ne doit pas s'annuler au dénominateur.", weight=1)
            add(c, "Factorisation", f"\\frac{{{L(sp.factor(num_))}}}{{{L(sp.factor(den_))}}}", "On factorise numérateur et dénominateur pour simplifier.", weight=1.5)
        add(c, "Forme simplifiée", f"{L(e)} = {L(r)}", "On simplifie les facteurs communs.", weight=3)
        res = r
    else:
        if e.free_symbols:
            raise InputError("« Calculer » attend une expression sans lettre. Pour une expression littérale, choisissez développer / factoriser / simplifier.")
        r = sp.nsimplify(sp.simplify(e)) if not e.has(sp.pi) else sp.simplify(e)
        # racines de l'énoncé : √50 = 5√2 (lues dans le texte saisi : SymPy simplifie dès la lecture)
        txt = re.sub(r"√\s*(\d+)", r"sqrt(\1)", str(p["expr"]))
        shown_roots = []
        for n in dict.fromkeys(re.findall(r"sqrt\(\s*(\d+)\s*\)", txt)):
            simp = sp.sqrt(int(n))
            if str(simp) != f"sqrt({n})":
                shown_roots.append(f"\\sqrt{{{n}}} = {L(simp)}")
        if shown_roots:
            add(c, "Simplification des racines", ",\\ ".join(shown_roots),
                "On extrait les carrés parfaits : √(a²b) = a√b.", rule="\\sqrt{a^2 b}=a\\sqrt b", weight=1.5)
        add(c, "Valeur exacte", f"{shown} = {L(r)}", "Calcul dans l'ordre des priorités (parenthèses, puissances, × ÷, + −).", weight=3)
        if not r.is_Integer and not (r.is_Rational and sp.denom(r) in (2, 4, 5, 8, 10)):
            add(c, "Valeur approchée", f"\\approx {Lf(r, 6)}", "Arrondi à 6 chiffres significatifs.", weight=0.5)
        return conclude(c, f"{L(r)}")
    _check_equal(c, e, res)
    return conclude(c, L(res))
