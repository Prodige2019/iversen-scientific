"""
Garde-fou de domaine : ne jamais « perdre » une condition d'existence en simplifiant.

Le bug type : ``exp(ln(x-5)) + 2x = 7``. SymPy simplifie dès la lecture ``exp(ln(x-5))`` en ``x-5`` :
l'équation devient ``3x-12=0`` et on annonce ``x = 4`` — alors que ``ln(x-5)`` n'existe que pour
``x > 5``. La solution correcte est ``S = ∅``.

Principe : on relit la saisie SANS évaluation (``evaluate=False``), ce qui conserve l'arbre tel que
l'élève l'a écrit, puis on en déduit l'ensemble de définition naturel :

* ``ln(u)``            → u > 0
* ``u^(p/q)`` (q pair) → u ≥ 0           * ``1/u``, ``u^(-n)`` → u ≠ 0
* ``tan(u)`` / ``cot(u)`` / ``sec`` / ``csc`` → cos(u) ≠ 0 / sin(u) ≠ 0
* ``arcsin(u)``, ``arccos(u)`` → −1 ≤ u ≤ 1
* ``u^v`` avec v non numérique → u > 0

Tout candidat-solution est ensuite confronté à cet ensemble : un candidat hors domaine est REJETÉ
(et la correction le dit explicitement), au lieu d'être annoncé comme solution.
"""
from __future__ import annotations

from typing import Iterable, List, Optional, Tuple

import sympy as sp
from sympy.parsing.sympy_parser import parse_expr

from . import pro_common as pc

x = pc.x


def raw_expr(text: str, extra: Optional[dict] = None) -> Optional[sp.Expr]:
    """Expression NON évaluée (conserve exp(ln(u)), (x²-1)/(x-1)…). None si illisible."""
    try:
        txt = pc.normalize_text(str(text))
        if not txt:
            return None
        pc._guard_text(txt)  # noqa: SLF001 - même garde-fou que P()
        loc = dict(pc._LOCALS)  # noqa: SLF001
        if extra:
            loc.update(extra)
        e = parse_expr(txt, local_dict=loc, transformations=pc._TRANSFORMS, evaluate=False)  # noqa: SLF001
        return e if isinstance(e, sp.Basic) else None
    except pc.GuardError:
        raise
    except Exception:  # noqa: BLE001
        return None


def _numeric(e) -> Optional[sp.Expr]:
    """Valeur exacte d'un exposant non évalué (Mul(1, Pow(2,-1)) -> 1/2)."""
    try:
        if getattr(e, "free_symbols", None):
            return None
        v = sp.nsimplify(e.doit() if hasattr(e, "doit") else e, rational=True)
        return v if v.is_number else None
    except Exception:  # noqa: BLE001
        return None


def constraints(expr: sp.Expr) -> List[Tuple[str, sp.Expr]]:
    """Liste (type, argument) des conditions d'existence portant sur x."""
    out: List[Tuple[str, sp.Expr]] = []
    seen = set()

    def add(kind: str, arg: sp.Expr) -> None:
        if not arg.has(x):
            return
        try:
            key = (kind, sp.srepr(arg.doit()))
        except Exception:  # noqa: BLE001
            key = (kind, sp.srepr(arg))
        if key in seen:
            return
        seen.add(key)
        out.append((kind, arg))

    for node in sp.preorder_traversal(expr):
        if isinstance(node, sp.log):
            add("log", node.args[0])
        elif isinstance(node, sp.Pow):
            base, ex = node.args
            if not base.has(x):
                continue
            n = _numeric(ex)
            if n is None:
                add("pos", base)                    # x**x, u**v : base > 0
            elif n.is_Rational and n.q != 1:
                if n < 0:
                    add("den", base)
                if n.q % 2 == 0:
                    add("rad", base) if n > 0 else add("radpos", base)
            elif n.is_number and n < 0:
                add("den", base)
        elif isinstance(node, sp.tan) or isinstance(node, getattr(sp, "sec", ())):
            add("tan", node.args[0])
        elif isinstance(node, (sp.cot, sp.csc)):
            add("cot", node.args[0])
        elif isinstance(node, (sp.asin, sp.acos)):
            add("arc", node.args[0])
        elif isinstance(node, sp.acosh):
            add("acosh", node.args[0])
        elif isinstance(node, sp.atanh):
            add("atanh", node.args[0])
    return out


def _solve_condition(kind: str, arg: sp.Expr) -> Optional[sp.Set]:
    R = sp.S.Reals
    u = sp.sympify(arg).doit() if hasattr(arg, "doit") else arg
    try:
        if kind in ("log", "pos", "radpos"):
            return sp.solveset(u > 0, x, R)
        if kind == "rad":
            return sp.solveset(u >= 0, x, R)
        if kind == "den":
            return R - sp.solveset(sp.Eq(u, 0), x, R)
        if kind == "tan":
            return R - sp.solveset(sp.Eq(sp.cos(u), 0), x, R)
        if kind == "cot":
            return R - sp.solveset(sp.Eq(sp.sin(u), 0), x, R)
        if kind == "arc":
            return sp.solveset(sp.And(u >= -1, u <= 1), x, R) if False else \
                sp.Intersection(sp.solveset(u >= -1, x, R), sp.solveset(u <= 1, x, R))
        if kind == "acosh":
            return sp.solveset(u >= 1, x, R)
        if kind == "atanh":
            return sp.Intersection(sp.solveset(u > -1, x, R), sp.solveset(u < 1, x, R))
    except Exception:  # noqa: BLE001
        return None
    return None


def natural_domain(*texts_or_exprs) -> sp.Set:
    """Ensemble de définition réel de l'écriture NON simplifiée (intersection de toutes les conditions)."""
    dom: sp.Set = sp.S.Reals
    for t in texts_or_exprs:
        e = t if isinstance(t, sp.Basic) else raw_expr(t)
        if e is None:
            continue
        for kind, arg in constraints(e):
            s = _solve_condition(kind, arg)
            if s is not None:
                dom = sp.Intersection(dom, s)
    try:
        dom = sp.simplify(dom) if not isinstance(dom, sp.Interval) else dom
    except Exception:  # noqa: BLE001
        pass
    return dom


def condition_lines(*texts_or_exprs) -> List[Tuple[str, str]]:
    """[(latex de la condition, explication)] — pour la rédaction « conditions d'existence »."""
    L = pc.L
    out: List[Tuple[str, str]] = []
    seen = set()
    for t in texts_or_exprs:
        e = t if isinstance(t, sp.Basic) else raw_expr(t)
        if e is None:
            continue
        for kind, arg in constraints(e):
            a = arg.doit() if hasattr(arg, "doit") else arg
            try:
                a = sp.simplify(a) if not a.is_Add else a
            except Exception:  # noqa: BLE001
                pass
            if kind == "log" or kind == "pos" or kind == "radpos":
                line = (f"{L(a)} > 0", "argument du logarithme strictement positif" if kind == "log" else "base strictement positive")
            elif kind == "rad":
                line = (f"{L(a)} \\geq 0", "radicande positif ou nul")
            elif kind == "den":
                line = (f"{L(a)} \\neq 0", "dénominateur non nul")
            elif kind == "tan":
                line = (f"\\cos\\left({L(a)}\\right) \\neq 0", "la tangente n'existe pas là où le cosinus s'annule")
            elif kind == "cot":
                line = (f"\\sin\\left({L(a)}\\right) \\neq 0", "la cotangente n'existe pas là où le sinus s'annule")
            elif kind == "arc":
                line = (f"-1 \\leq {L(a)} \\leq 1", "argument de arcsin/arccos dans [−1 ; 1]")
            elif kind == "acosh":
                line = (f"{L(a)} \\geq 1", "argument de argch supérieur ou égal à 1")
            else:
                line = (f"-1 < {L(a)} < 1", "argument de argth strictement compris entre −1 et 1")
            if line[0] not in seen:
                seen.add(line[0])
                out.append(line)
    return out


def filter_solutions(sols: Iterable, dom: sp.Set) -> Tuple[List, List]:
    """Sépare les candidats (retenus, rejetés) selon l'appartenance au domaine naturel."""
    keep, bad = [], []
    for s in sols:
        try:
            ok = dom.contains(s) is not sp.false
        except Exception:  # noqa: BLE001
            ok = True
        (keep if ok else bad).append(s)
    return keep, bad
