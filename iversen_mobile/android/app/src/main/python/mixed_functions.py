"""
Fonctions composées/mélangées (exp∘ln, ln∘√, sin∘ln, |ln x|, x^x…) et un ÉVALUATEUR RÉEL indépendant.

L'évaluateur n'utilise pas SymPy pour décider si f(x) existe : il parcourt l'expression telle qu'écrite et
refuse tout calcul interdit dans ℝ (ln d'un nombre ≤ 0, racine d'un négatif, division par 0, tan en π/2…).
Il sert d'oracle pour vérifier l'ensemble de définition et la dérivée calculés par l'application.
"""
import math
from typing import Optional

import sympy as sp

MIXED = [
    "(exp[log(4x-1)])/1-exp(x)", "ln(exp(x)-1)", "exp(ln(x))", "sqrt(ln(x))", "ln(sqrt(x)-1)", "sin(ln(x))", "exp(1/x)",
    "ln(x)/exp(x)", "x*ln(1+1/x)", "1/(1+exp(-x))", "arctan(exp(x))", "abs(ln(x))", "sqrt(exp(x)-1)", "ln(1+exp(x))",
    "(exp(x)-1)/x", "x^x", "cos(exp(x))", "sqrt(x^2-4)*ln(x)", "ln(x^2-3x+2)/sqrt(4-x)", "(x+1)*exp(1/(x-1))",
    "exp(sqrt(x))/x", "ln(ln(x))", "sqrt(1-exp(-x))", "log(x)^2", "2^x+3^(-x)", "x^2*exp(-x)", "exp(x)/(exp(x)+1)",
    "ln((x+1)/(x-1))", "ln(exp[2x]-3exp[x]+2)", "sqrt[x]*exp[-x]", "(ln[x])^2/x", "exp[x]*ln[1+x^2]",
]


def real_eval(e: sp.Expr, v: float) -> Optional[float]:
    """Valeur réelle de e en x=v, ou None si une opération sort de ℝ."""

    def ev(n):
        if n.is_Number:
            return float(n)
        if n is sp.pi:
            return math.pi
        if n is sp.E:
            return math.e
        if n.is_Symbol:
            return v
        if isinstance(n, sp.Add):
            vals = [ev(a) for a in n.args]
            return None if any(t is None for t in vals) else sum(vals)
        if isinstance(n, sp.Mul):
            r = 1.0
            for a in n.args:
                t = ev(a)
                if t is None:
                    return None
                r *= t
            return r
        if isinstance(n, sp.Pow):
            b, ex = ev(n.base), ev(n.exp)
            if b is None or ex is None:
                return None
            if b == 0:
                return None if ex <= 0 else 0.0
            if b < 0 and abs(ex - round(ex)) > 1e-12:
                return None
            try:
                r = b ** ex
            except (OverflowError, ZeroDivisionError):
                return None
            return None if isinstance(r, complex) or math.isnan(r) else (1e300 if math.isinf(r) else r)
        f = n.func
        a = [ev(t) for t in n.args]
        if any(t is None for t in a):
            return None
        a0 = a[0]
        try:
            if f is sp.exp:
                try:
                    r = math.exp(a0)
                except OverflowError:
                    return 1e300                  # définie mais gigantesque (ex. exp(1/x) près de 0⁺)
            elif f is sp.log:
                if a0 <= 0:
                    return None
                r = math.log(a0) if len(a) == 1 else math.log(a0, a[1])
            elif f is sp.sin:
                r = math.sin(a0)
            elif f is sp.cos:
                r = math.cos(a0)
            elif f is sp.tan:
                if abs(math.cos(a0)) < 1e-9:
                    return None
                r = math.tan(a0)
            elif f is sp.atan:
                r = math.atan(a0)
            elif f is sp.asin:
                r = math.asin(a0)
            elif f is sp.acos:
                r = math.acos(a0)
            elif f is sp.Abs:
                r = abs(a0)
            else:
                return None
        except (ValueError, OverflowError):
            return None
        return None if math.isinf(r) or math.isnan(r) else r

    return ev(e)
