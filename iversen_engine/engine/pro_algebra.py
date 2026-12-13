"""Algèbre : équations (toutes méthodes de lycée), inéquations avec tableau de signes, systèmes."""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

import sympy as sp
from sympy import oo
from sympy.calculus.util import continuous_domain

from .pro_common import (F, InputError, L, P, S_, add, boxed, conclude, new, normalize_text, parse_interval, solset, solver, x)
from . import domain_guard as dg

CAT = "Algèbre"
REL = re.compile(r"(<=|>=|!=|<|>|=)")


def _split_eq(s: str) -> Tuple[sp.Expr, sp.Expr]:
    txt = normalize_text(s)
    if txt.count("=") != 1 or "<" in txt or ">" in txt:
        raise InputError("Écrivez une équation avec un seul signe « = ».")
    a, b = txt.split("=")
    return P(a), P(b)


def _domain(f: sp.Expr) -> sp.Set:
    try:
        return continuous_domain(f, x, sp.S.Reals)
    except Exception:  # noqa: BLE001
        return sp.S.Reals


def _real_solutions(f: sp.Expr, dom: sp.Set = sp.S.Reals) -> Optional[List[sp.Expr]]:
    try:
        s = sp.solveset(sp.Eq(f, 0), x, dom)
    except Exception:  # noqa: BLE001
        return None
    if isinstance(s, sp.FiniteSet):
        return sorted(list(s), key=lambda v: float(sp.N(v)))
    if s == sp.S.EmptySet:
        return []
    return None


def _check(c, lhs, rhs, sols) -> None:
    rows = []
    for s in sols[:6]:
        try:
            lv, rv = sp.simplify(lhs.subs(x, s)), sp.simplify(rhs.subs(x, s))
            ok = abs(complex(sp.N(lv - rv))) < 1e-9
        except Exception:  # noqa: BLE001
            continue
        mark = "\\checkmark" if ok else "\\times"
        rows.append(f"x={L(s)} : \\; {L(lv)} = {L(rv)} \\;{mark}")
    if rows:
        add(c, "Vérification", "\\begin{aligned}" + " \\\\ ".join(r.replace(" : \\;", " &: \\;", 1) for r in rows) + "\\end{aligned}",
            "On remplace x par chaque solution dans l'équation de départ.", weight=1)


def _poly_x(f: sp.Expr) -> Optional[sp.Poly]:
    try:
        return sp.Poly(sp.together(f).as_numer_denom()[0], x) if sp.together(f).as_numer_denom()[1].free_symbols == set() else None
    except Exception:  # noqa: BLE001
        return None


def _quad_steps(c, a, b, cc, var: str = "x", title="Résolution du trinôme") -> List[sp.Expr]:
    disc = sp.simplify(b**2 - 4 * a * cc)
    add(c, f"Discriminant ({title})",
        f"\\Delta = b^2-4ac = {L(b)}^2 - 4\\times{L(a)}\\times{L(cc)} = {L(disc)}",
        "On calcule Δ pour connaître le nombre de racines réelles.", "\\Delta=b^2-4ac", weight=1.5)
    if disc > 0:
        r1, r2 = sp.simplify((-b - sp.sqrt(disc)) / (2 * a)), sp.simplify((-b + sp.sqrt(disc)) / (2 * a))
        rs = sorted([r1, r2], key=lambda v: float(sp.N(v)))
        add(c, "Δ > 0 : deux racines réelles",
            f"{var}_1 = \\frac{{-b-\\sqrt{{\\Delta}}}}{{2a}} = {L(rs[0])} \\qquad {var}_2 = \\frac{{-b+\\sqrt{{\\Delta}}}}{{2a}} = {L(rs[1])}",
            "Δ est strictement positif.", "x=\\frac{-b\\pm\\sqrt{\\Delta}}{2a}", weight=2)
        return rs
    if disc == 0:
        r = sp.simplify(-b / (2 * a))
        add(c, "Δ = 0 : racine double", f"{var}_0 = -\\frac{{b}}{{2a}} = {L(r)}", "Une seule racine (double).", weight=2)
        return [r]
    add(c, "Δ < 0 : pas de racine réelle",
        f"\\Delta = {L(disc)} < 0", "Le trinôme ne s'annule jamais dans ℝ (deux racines complexes conjuguées).", weight=2)
    return []


def _fmt_family(a: sp.Expr, period: str) -> str:
    return f"{L(a)} + {period}k" if a != 0 else f"{period}k"


# ----------------------------------------------------------------------------
# Trigonométrie
# ----------------------------------------------------------------------------

def _trig_equation(c, f: sp.Expr, lhs, rhs) -> Optional[List[sp.Expr]]:
    trigs = list(f.atoms(sp.sin, sp.cos, sp.tan))
    args = {t.args[0] for t in trigs}
    kinds = {type(t) for t in trigs}
    if len(args) != 1:
        return None
    u = list(args)[0]
    pu = sp.Poly(u, x)
    if pu.degree() != 1:
        return None
    a_, b_ = pu.all_coeffs()
    fn = list(kinds)[0] if len(kinds) == 1 else None
    kx = sp.Dummy("K")
    k = sp.Symbol("k", integer=True)
    twopi = 2 * sp.pi
    sols_in_period: List[sp.Expr] = []
    if fn is not None:
        T = sp.Symbol("T")
        g = sp.expand(f.subs(fn(u), T))
        if g.has(x):
            return None
        pT = sp.Poly(g, T)
        name = {sp.sin: "\\sin", sp.cos: "\\cos", sp.tan: "\\tan"}[fn]
        if pT.degree() >= 2:
            add(c, "Changement d'inconnue", f"T = {name}\\left({L(u)}\\right) \\;\\Rightarrow\\; {L(pT.as_expr())} = 0",
                "On pose T égal à la ligne trigonométrique : l'équation devient polynomiale en T.", weight=2)
            if pT.degree() == 2:
                aa, bb, cc2 = pT.all_coeffs()
                roots = _quad_steps(c, aa, bb, cc2, "T", "en T")
            else:
                roots = [r for r in sp.solve(pT.as_expr(), T) if r.is_real]
                add(c, "Racines en T", solset(roots, "T"), "Résolution de l'équation polynomiale en T.", weight=1.5)
        else:
            roots = [r for r in sp.solve(pT.as_expr(), T)]
        fams = []
        txt_rows = []
        valid_roots = []
        for r in roots:
            if fn in (sp.sin, sp.cos) and (abs(sp.N(r)) > 1 + 1e-12):
                txt_rows.append(f"{name}\\left({L(u)}\\right) = {L(r)} \\text{{ impossible car }} |{L(r)}|>1")
                continue
            valid_roots.append(r)
            if fn is sp.cos:
                al = sp.acos(r)
                txt_rows.append(f"\\cos\\left({L(u)}\\right)=\\cos\\left({L(al)}\\right) \\Rightarrow {L(u)} = {L(al)} + 2k\\pi \\ \\text{{ ou }}\\ {L(u)} = -{L(al)} + 2k\\pi")
                fams += [(al, twopi), (-al, twopi)]
            elif fn is sp.sin:
                al = sp.asin(r)
                txt_rows.append(f"\\sin\\left({L(u)}\\right)=\\sin\\left({L(al)}\\right) \\Rightarrow {L(u)} = {L(al)} + 2k\\pi \\ \\text{{ ou }}\\ {L(u)} = {L(sp.pi - al)} + 2k\\pi")
                fams += [(al, twopi), (sp.pi - al, twopi)]
            else:
                al = sp.atan(r)
                txt_rows.append(f"\\tan\\left({L(u)}\\right)=\\tan\\left({L(al)}\\right) \\Rightarrow {L(u)} = {L(al)} + k\\pi")
                fams += [(al, sp.pi)]
        add(c, "Équations élémentaires", "\\begin{aligned}" + " \\\\ ".join(txt_rows) + "\\end{aligned}" if txt_rows else "\\text{aucune}",
            "On résout chaque équation élémentaire à l'aide des valeurs remarquables du cercle trigonométrique.",
            {"\\cos": "\\cos\\alpha=\\cos\\beta \\iff \\alpha=\\pm\\beta+2k\\pi",
             "\\sin": "\\sin\\alpha=\\sin\\beta \\iff \\alpha=\\beta+2k\\pi \\text{ ou } \\alpha=\\pi-\\beta+2k\\pi",
             "\\tan": "\\tan\\alpha=\\tan\\beta \\iff \\alpha=\\beta+k\\pi"}[name], weight=2.5)
        # retour à x : x = (u - b)/a
        xfams = [(sp.simplify((al - b_) / a_), sp.simplify(per / a_)) for al, per in fams]
        # dédoublonnage
        seen, uniq = set(), []
        for al, per in xfams:
            key = (sp.nsimplify(sp.N((al % per) if per != 0 else al, 12), rational=False), per)
            if key not in seen:
                seen.add(key)
                uniq.append((al, per))
        if uniq:
            fam_tex = " \\\\ ".join(f"x = {L(sp.simplify(al))} + {L(per)}\\,k" for al, per in uniq)
            add(c, "Solutions générales (k ∈ ℤ)", "\\begin{aligned}" + fam_tex.replace("x =", "x &=") + "\\end{aligned}",
                "On isole x ; k désigne un entier relatif quelconque.", weight=2.5)
        # solutions dans [0 ; 2π[
        found = set()
        for al, per in uniq:
            for kk in range(-40, 41):
                v = sp.simplify(al + per * kk)
                fv = float(sp.N(v))
                if -1e-12 <= fv < float(2 * sp.pi) - 1e-12:
                    found.add(v)
        sols_in_period = sorted(found, key=lambda v: float(sp.N(v)))
        if sols_in_period:
            add(c, "Solutions dans [0 ; 2π[", solset(sols_in_period),
                "On retient les valeurs de k pour lesquelles x appartient à l'intervalle demandé.", weight=1.5)
        elif not uniq:
            add(c, "Conclusion", "\\mathcal{S}=\\varnothing", "L'équation n'a aucune solution réelle.", weight=1.5)
        return sols_in_period
    # mélange sin/cos : résolution sur une période
    per = sp.periodicity(f, x)
    if per is None:
        return None
    sols = sp.solveset(f, x, sp.Interval.Ropen(0, per))
    if not isinstance(sols, sp.FiniteSet):
        return None
    ss = sorted(list(sols), key=lambda v: float(sp.N(v)))
    add(c, f"Solutions sur une période [0 ; {L(per)}[", solset(ss),
        "La fonction est périodique : on résout sur une période, puis on ajoute les multiples de la période.", weight=2)
    add(c, "Solutions générales (k ∈ ℤ)", " \\; ; \\; ".join(f"x = {L(s)} + {L(per)}\\,k" for s in ss),
        "Toutes les solutions s'obtiennent en ajoutant k fois la période.", weight=2)
    return ss


# ----------------------------------------------------------------------------
# Valeurs absolues
# ----------------------------------------------------------------------------

def _abs_cases(c, f: sp.Expr) -> Optional[List[sp.Expr]]:
    abss = list(f.atoms(sp.Abs))
    if not abss or len(abss) > 3:
        return None
    pts = set()
    for a in abss:
        for r in sp.solve(a.args[0], x):
            if r.is_real:
                pts.add(r)
    pts = sorted(pts, key=lambda v: float(sp.N(v)))
    bounds = [-oo] + pts + [oo]
    sols, rows = [], []
    for lo, hi in zip(bounds[:-1], bounds[1:]):
        iv = sp.Interval(lo, hi, lo != -oo and False, True) if False else sp.Interval.open(lo, hi)
        if lo == -oo:
            sample = (hi - 1) if hi != oo else 0
        elif hi == oo:
            sample = lo + 1
        else:
            sample = (lo + hi) / 2
        sub = f
        signs = []
        for a in abss:
            sg = sp.sign(sp.N(a.args[0].subs(x, sample)))
            sub = sub.subs(a, a.args[0] if sg > 0 else -a.args[0])
            signs.append("+" if sg > 0 else "-")
        sub = sp.expand(sub)
        closed = sp.Interval(lo, hi) if lo != -oo and hi != oo else (sp.Interval(lo, hi) if False else iv)
        # intervalle fermé aux bornes finies (les bornes seront vérifiées)
        l_open = lo == -oo
        r_open = hi == oo
        cur = sp.Interval(lo, hi, l_open, r_open)
        r = _real_solutions(sub, cur)
        if r is None:
            return None
        rows.append(f"x \\in {S_(cur)} : \\; {L(sub)} = 0 \\;\\Rightarrow\\; " + ("\\varnothing" if not r else ", ".join(L(v) for v in r)))
        sols += r
    add(c, "Disjonction des cas (signe des expressions sous les valeurs absolues)",
        "\\begin{aligned}" + " \\\\ ".join(rows).replace(" : \\;", " &: \\;") + "\\end{aligned}",
        "On supprime les valeurs absolues en étudiant le signe de chaque expression sur chaque intervalle.",
        "|u| = u \\text{ si } u \\ge 0\\ ;\\quad |u| = -u \\text{ si } u \\le 0", weight=3)
    uniq = sorted(set(sols), key=lambda v: float(sp.N(v)))
    return uniq


# ----------------------------------------------------------------------------
# Solveur d'équation principal
# ----------------------------------------------------------------------------

@solver("equation", CAT, "Mathématiques", "Équation (tout type)", "6e–Université",
        [F("eq", "Équation", "x^4 - 5x^2 + 4 = 0", hint="ex. 2cos(x)-1=0 ; |2x-1|=5 ; sqrt(2x+1)=x-1"),
         F("domain", "Résoudre dans", "ℝ", "select", ["ℝ", "ℂ"]),
         F("interval", "Sur l'intervalle (facultatif)", "", hint="ex. [0 ; 2π] ou ]-π ; π]", optional=True)],
        [{"eq": "3x+2=11", "domain": "ℝ"}, {"eq": "cos(x)=sin(x)", "domain": "ℝ", "interval": "[0 ; 2π]"}, {"eq": "x^2-4=0", "domain": "ℝ", "interval": "[0 ; 5]"}, {"eq": "3x+2=11", "domain": "ℝ"}, {"eq": "x^2-5x+6=0", "domain": "ℝ"}, {"eq": "x^4-5x^2+4=0", "domain": "ℝ"},
         {"eq": "2cos(x)-1=0", "domain": "ℝ"}, {"eq": "2cos(x)^2-cos(x)-1=0", "domain": "ℝ"}, {"eq": "|2x-1|=5", "domain": "ℝ"},
         {"eq": "sqrt(2x+1)=x-1", "domain": "ℝ"}, {"eq": "(x+1)/(x-2)=3", "domain": "ℝ"}, {"eq": "exp(2x)-3exp(x)+2=0", "domain": "ℝ"},
         {"eq": "ln(x)+ln(x-1)=ln(6)", "domain": "ℝ"}, {"eq": "x^3-6x^2+11x-6=0", "domain": "ℝ"}, {"eq": "x^2+x+1=0", "domain": "ℂ"}],
        ["équation", "résoudre", "racine", "bicarrée"])
def equation(p):
    lhs, rhs = _split_eq(p["eq"])
    f = sp.expand(lhs - rhs)
    iv = parse_interval(p["interval"]) if p.get("interval", "").strip() else None
    c = new("Résolution d'équation", f"{L(lhs)} = {L(rhs)}" + (f" \\quad (x \\in {S_(iv)})" if iv is not None else ""))
    add(c, "Équation à résoudre", f"{L(lhs)} = {L(rhs)}", "On ramène tout dans un membre : f(x) = 0.", weight=0.5)
    if p["domain"] == "ℂ":
        try:
            # x est déclaré RÉEL dans tout le moteur : pour chercher des racines complexes on passe à un symbole complexe
            zc = sp.Symbol("x")
            ss = sp.solve(f.subs(x, zc), zc, dict=False)
        except Exception as e:  # noqa: BLE001
            raise InputError("Résolution dans ℂ impossible : " + str(e)[:80])
        add(c, "Résolution dans ℂ", solset(ss), "Les racines complexes d'un polynôme de degré n sont au nombre de n, comptées avec multiplicité.", weight=3)
        return conclude(c, solset(ss))

    dom = _domain(f)
    sols: Optional[List[sp.Expr]] = None
    num_, den_ = sp.fraction(sp.together(f))
    has_den = den_.has(x)
    radical = any(pw.exp.is_Rational and pw.exp.q != 1 and pw.base.has(x) for pw in f.atoms(sp.Pow))

    # Domaine NATUREL de l'écriture non simplifiée : exp(ln(x-5)) n'existe que pour x > 5, même si SymPy
    # l'a réduit à x-5 dès la lecture. Tout candidat hors de cet ensemble sera rejeté plus bas.
    _txt_sides = normalize_text(p["eq"]).split("=")
    _raws = [dg.raw_expr(t) for t in _txt_sides]
    _raws = [r for r in _raws if r is not None]
    nat_dom = dg.natural_domain(*_raws) if _raws else sp.S.Reals
    nat_conds = dg.condition_lines(*_raws) if _raws else []
    if nat_conds and not (f.has(sp.log) or radical or has_den):
        add(c, "Conditions d'existence",
            "\\begin{cases} " + " \\\\ ".join(a for a, _ in nat_conds) + " \\end{cases} \\Rightarrow\\ D = " + S_(nat_dom),
            "Dans l'énoncé, " + " ; ".join(b for _, b in nat_conds) + ". On ne retiendra que les solutions appartenant à D, même si l'on simplifie ensuite l'écriture.",
            warning="Exemple : e^{ln u} = u n'est vrai que pour u > 0 — la simplification fait perdre cette condition.", weight=2)

    if f.has(sp.Abs):
        sols = _abs_cases(c, f)
    elif f.has(sp.sin) or f.has(sp.cos) or f.has(sp.tan):
        sols = _trig_equation(c, f, lhs, rhs)
        if sols is not None and iv is not None:
            try:
                sv = sp.solveset(f, x, iv)
            except Exception:  # noqa: BLE001
                sv = None
            if isinstance(sv, sp.FiniteSet) or sv == sp.S.EmptySet:
                ss_iv = sorted(list(sv), key=lambda v: float(sp.N(v)))
                add(c, f"Solutions dans {S_(iv)}", solset(ss_iv, "\\mathcal{S}"),
                    "On retient, parmi les solutions générales (k ∈ ℤ), celles qui appartiennent à l'intervalle demandé.", weight=2.5)
                return conclude(c, solset(ss_iv, "\\mathcal{S}") if ss_iv else "\\mathcal{S}=\\varnothing")
        if sols is not None:
            return conclude(c, solset(sols, "\\mathcal{S}_{[0;2\\pi[}") if sols else "\\mathcal{S}=\\varnothing",
                            "Les solutions générales (k ∈ ℤ) figurent à l'étape précédente ; ci-dessus, celles de [0 ; 2π[.")
    elif f.has(sp.exp):
        X = sp.Symbol("X", positive=True)
        try:
            g = f.replace(lambda e: e.func == sp.exp, lambda e: X ** sp.simplify(e.args[0] / x))
            if not g.has(x) and sp.Poly(sp.expand(g), X).degree() >= 1:
                pg = sp.Poly(sp.expand(g), X)
                add(c, "Changement d'inconnue", f"X = e^{{x}} > 0 \\;\\Rightarrow\\; {L(pg.as_expr())} = 0",
                    "On pose X = eˣ (X est strictement positif) pour se ramener à une équation polynomiale.", weight=2)
                if pg.degree() == 2:
                    aa, bb, cc2 = pg.all_coeffs()
                    Xs = _quad_steps(c, aa, bb, cc2, "X", "en X")
                else:
                    Xs = [r for r in sp.solve(pg.as_expr(), X) if r.is_real]
                    add(c, "Racines en X", solset(Xs, "X"), "Résolution en X.")
                good = [r for r in Xs if r > 0]
                if len(good) != len(Xs):
                    add(c, "Tri des solutions", "X>0", "Une exponentielle est strictement positive : on rejette les valeurs X ≤ 0.", weight=1)
                sols = sorted({sp.simplify(sp.log(r)) for r in good}, key=lambda v: float(sp.N(v)))
                add(c, "Retour à x", " ; ".join(f"e^{{x}}={L(r)} \\Rightarrow x = \\ln\\left({L(r)}\\right) = {L(sp.simplify(sp.log(r)))}" for r in good) or "\\text{aucune}",
                    "On applique le logarithme népérien.", "e^{x}=a \\iff x=\\ln a \\ (a>0)", weight=2)
        except Exception:  # noqa: BLE001
            sols = None
    elif f.has(sp.log):
        add(c, "Ensemble de validité", f"D = {S_(dom)}", "Le logarithme exige un argument strictement positif : on détermine d'abord le domaine.", weight=2)
        sols = _real_solutions(f, dom)
        if sols is not None:
            add(c, "Résolution", solset(sols), "On transforme avec ln a + ln b = ln(ab) puis on compose par l'exponentielle ; on ne garde que les solutions appartenant au domaine.", weight=2.5)
    elif radical:
        add(c, "Ensemble de validité", f"D = {S_(dom)}", "Le radicande doit être positif ou nul.", weight=1.5)
        cand = []
        try:
            # candidats obtenus EN ÉLEVANT AU CARRÉ (c'est ce que fait l'élève) : ils contiennent
            # d'éventuelles solutions étrangères que la vérification doit éliminer.
            cand = [r for r in sp.solve(sp.expand(lhs**2 - rhs**2), x) if getattr(r, "is_real", True) is not False]
            cand = sorted(set(cand), key=lambda v: float(sp.N(v)))
        except Exception:  # noqa: BLE001
            cand = []
        add(c, "Élévation au carré", "\\left(" + L(lhs) + "\\right)^2 = \\left(" + L(rhs) + "\\right)^2 \\Rightarrow \\text{candidats : } " + (", ".join(L(r) for r in cand) or "\\text{aucun}"),
            "Élever au carré peut introduire des solutions étrangères : on doit vérifier chaque candidat.",
            "a=b \\Rightarrow a^2=b^2 \\ (\\text{réciproque fausse})", warning="Ne jamais oublier la vérification dans l'équation initiale.", weight=2)
        good, bad = [], []
        for r in cand:
            val = abs(complex(sp.N(lhs.subs(x, r) - rhs.subs(x, r))))
            (good if val < 1e-9 and dom.contains(r) is not sp.false else bad).append(r)
        if bad:
            add(c, "Solutions rejetées", ", ".join(L(r) for r in bad) + " \\;\\text{ ne vérifient pas l'équation}",
                "Solutions étrangères introduites par l'élévation au carré : on les écarte après vérification dans l'équation de départ.", weight=1)
        sols = sorted(good, key=lambda v: float(sp.N(v)))
    elif has_den:
        zs = _real_solutions(den_) or []
        add(c, "Valeurs interdites", f"{L(den_)} = 0 \\iff x \\in {solset(zs, '').replace('= ', '', 1)}" if zs else f"{L(den_)} \\neq 0 \\ \\forall x",
            "On exclut les valeurs qui annulent un dénominateur.", weight=1.5)
        add(c, "Mise au même dénominateur", f"\\frac{{{L(sp.expand(num_))}}}{{{L(den_)}}} = 0 \\iff {L(sp.expand(num_))} = 0",
            "Un quotient est nul si et seulement si son numérateur est nul (et son dénominateur non nul).", weight=1.5)
        sols = [r for r in (_real_solutions(num_) or []) if r not in zs]
        sols = sorted(sols, key=lambda v: float(sp.N(v)))
    else:
        poly = sp.Poly(sp.expand(f), x) if f.is_polynomial(x) else None
        if poly is not None:
            d = poly.degree()
            co = poly.all_coeffs()
            if d == 0:
                add(c, "Constante", f"{L(co[0])} = 0", "Aucune inconnue : l'équation est impossible ou toujours vraie.")
                sols = [] if co[0] != 0 else None
                if co[0] == 0:
                    return conclude(c, "\\mathcal{S}=\\mathbb{R}")
            elif d == 1:
                a_, b_ = co
                add(c, "Équation du premier degré", f"{L(a_)}x + {L(b_)} = 0 \\iff x = -\\frac{{{L(b_)}}}{{{L(a_)}}}",
                    "On isole x.", weight=2)
                sols = [sp.simplify(-b_ / a_)]
            elif d == 2:
                sols = _quad_steps(c, *co)
            elif d == 4 and poly.coeff_monomial(x**3) == 0 and poly.coeff_monomial(x) == 0:
                a_, b_, c_ = poly.coeff_monomial(x**4), poly.coeff_monomial(x**2), poly.coeff_monomial(1)
                add(c, "Équation bicarrée : changement d'inconnue", f"X = x^2 \\geq 0 \\;\\Rightarrow\\; {L(a_)}X^2 + {L(b_)}X + {L(c_)} = 0",
                    "Une équation de la forme ax⁴ + bx² + c = 0 s'appelle bicarrée : on pose X = x² (avec X ≥ 0).", weight=2)
                Xs = _quad_steps(c, a_, b_, c_, "X", "en X")
                keep = [r for r in Xs if r >= 0]
                if len(keep) != len(Xs):
                    add(c, "Tri des valeurs de X", "X \\geq 0", "Un carré est positif : on rejette les valeurs négatives de X.", weight=1)
                rows = []
                sols_set = set()
                for r in keep:
                    if r == 0:
                        rows.append("x^2 = 0 \\Rightarrow x = 0")
                        sols_set.add(sp.Integer(0))
                    else:
                        sr = sp.sqrt(r)
                        rows.append(f"x^2 = {L(r)} \\Rightarrow x = -{L(sr)} \\text{{ ou }} x = {L(sr)}")
                        sols_set |= {sr, -sr}
                add(c, "Retour à x", "\\begin{aligned}" + " \\\\ ".join(rows).replace("x^2 =", "x^2 &=", 1) + "\\end{aligned}" if rows else "\\text{aucune}",
                    "On résout x² = X pour chaque valeur de X retenue.", weight=2)
                sols = sorted(sols_set, key=lambda v: float(sp.N(v)))
            else:
                fl = sp.factor_list(poly.as_expr())
                lin_rt = [r for r in sp.roots(poly, filter="R").keys()] if True else []
                facs = " \\times ".join(f"\\left({L(b)}\\right)" + (f"^{{{m}}}" if m > 1 else "") for b, m in fl[1])
                lead = (L(fl[0]) + " \\times ") if fl[0] != 1 else ""
                add(c, "Factorisation", f"{L(poly.as_expr())} = {lead}{facs}",
                    "On cherche une racine évidente (diviseurs du terme constant) puis on factorise par (x − racine).",
                    "A\\times B=0 \\iff A=0 \\text{ ou } B=0", weight=2.5)
                sols = _real_solutions(poly.as_expr())
    if sols is None:
        sols = _real_solutions(f, dom)
        if sols is None:
            try:
                sols = sorted([r for r in sp.solve(f, x) if r.is_real], key=lambda v: float(sp.N(v)))
            except Exception as e:  # noqa: BLE001
                raise InputError("Cette équation n'admet pas de forme exacte exploitable : utilisez la résolution approchée en ligne. " + str(e)[:60])
        add(c, "Résolution", solset(sols), "Résolution symbolique exacte avec vérification dans le domaine.", weight=3)
    if iv is not None:
        inside = [r for r in sols if iv.contains(r) is not sp.false]
        add(c, f"Restriction à {S_(iv)}", f"\\mathcal{{S}}_{{{S_(iv)}}} = " + (", ".join(L(r) for r in inside) if inside else "\\varnothing"),
            "On ne garde que les solutions qui appartiennent à l'intervalle imposé par l'énoncé.", weight=1.5)
        sols = inside
    keep, bad = dg.filter_solutions(sols, nat_dom)
    if bad:
        add(c, "Solutions rejetées (hors du domaine)",
            ", ".join(L(r) for r in bad) + " \\notin " + S_(nat_dom),
            "Ces valeurs annulent l'équation simplifiée mais ne vérifient pas les conditions d'existence de l'énoncé de départ : ce ne sont pas des solutions.",
            warning="Toujours confronter les candidats aux conditions d'existence (logarithme, racine, dénominateur).", weight=2)
        sols = keep
    _check(c, lhs, rhs, sols)
    add(c, "Conclusion", solset(sols), "Ensemble des solutions réelles." if sols else "L'équation n'a pas de solution réelle.", weight=1)
    return conclude(c, solset(sols))


# ----------------------------------------------------------------------------
# Tableau de signes
# ----------------------------------------------------------------------------

def _sign_symbol(v) -> str:
    return "+" if v > 0 else ("-" if v < 0 else "0")


def sign_table_latex(expr: sp.Expr) -> Optional[str]:
    """Tableau de signes (polynôme / fraction rationnelle) en LaTeX array."""
    num_, den_ = sp.fraction(sp.together(expr))
    if not (num_.is_polynomial(x) and den_.is_polynomial(x)):
        return None
    cst_n, fn = sp.factor_list(num_)
    cst_d, fd = sp.factor_list(den_)
    factors = [(b, m, "n") for b, m in fn if b.has(x)] + [(b, m, "d") for b, m in fd if b.has(x)]
    if not factors:
        return None
    pts = set()
    for b, _, _ in factors:
        for r in sp.real_roots(sp.Poly(b, x)) if sp.Poly(b, x).degree() > 0 else []:
            pts.add(sp.simplify(r))
    pts = sorted(pts, key=lambda v: float(sp.N(v)))
    bounds = [-oo] + pts + [oo]

    def sample(i):
        lo, hi = bounds[i], bounds[i + 1]
        if lo == -oo:
            return (hi - 1) if hi != oo else sp.Integer(0)
        if hi == oo:
            return lo + 1
        return (lo + hi) / 2

    cols = "c|" + "c" * (2 * len(pts) + 3)
    header = ["x", "-\\infty"]
    for r in pts:
        header += ["", L(r)]
    header += ["", "+\\infty"]
    rows = [" & ".join(header)]
    den_roots = set()
    for b, _, kind in factors:
        if kind == "d":
            den_roots |= set(sp.real_roots(sp.Poly(b, x)))
    all_rows = []
    for b, m, kind in factors:
        rts = set(sp.real_roots(sp.Poly(b, x)))
        cells = [L(b) + (f"^{{{m}}}" if m > 1 else ""), ""]
        for i in range(len(bounds) - 1):
            sv = sp.N((b ** m).subs(x, sample(i)))
            cells.append(_sign_symbol(sv))
            if i < len(pts):
                cells.append(("\\|" if kind == "d" else "0") if pts[i] in rts else "")
        rows_line = cells
        all_rows.append(rows_line)
    # ligne produit
    tot = ["f(x)", ""]
    for i in range(len(bounds) - 1):
        sv = sp.N(expr.subs(x, sample(i)))
        tot.append(_sign_symbol(sv))
        if i < len(pts):
            r = pts[i]
            if r in den_roots:
                tot.append("\\|")
            else:
                try:
                    v = sp.simplify(expr.subs(x, r))
                    tot.append("0" if v == 0 else "")
                except Exception:  # noqa: BLE001
                    tot.append("")
    # réalignement : header a 2 + (2n+1) cellules ; lignes idem
    lines = [" & ".join(header) + " \\\\ \\hline"] + [" & ".join(r) + " \\\\" for r in all_rows] + ["\\hline " + " & ".join(tot)]
    return f"\\begin{{array}}{{{cols}}} " + " ".join(lines) + " \\end{array}"


_REL_TXT = {"<": "<", ">": ">", "<=": "\\leq", ">=": "\\geq"}


def _parse_ineq(s: str) -> Tuple[sp.Expr, sp.Expr, str]:
    txt = normalize_text(s)
    m = list(re.finditer(r"<=|>=|<|>", txt))
    if len(m) != 1:
        raise InputError("Écrivez une inéquation avec un seul signe parmi <, >, ≤, ≥.")
    op = m[0].group()
    a, b = txt.split(op)
    return P(a), P(b), op


def _rel(f: sp.Expr, op: str):
    return {"<": f < 0, ">": f > 0, "<=": f <= 0, ">=": f >= 0}[op]


def _solve_ineq_set(f: sp.Expr, op: str) -> sp.Set:
    dom = _domain(f)
    try:
        from sympy.solvers.inequalities import solve_univariate_inequality
        s = solve_univariate_inequality(_rel(f, op), x, relational=False)
    except Exception:  # noqa: BLE001
        raise InputError("Cette inéquation dépasse les capacités de résolution exacte du moteur local.")
    return sp.Intersection(s, dom)


@solver("inequality", CAT, "Mathématiques", "Inéquation (tout type)", "4e–Université",
        [F("ineq", "Inéquation", "(x-1)/(x+2) >= 0", hint="ex. x^2-3x+2<0 ; sqrt(x+1)<x-1 ; |x-2|<=3 ; ln(x)>1"),
         F("interval", "Sur l'intervalle (facultatif)", "", hint="ex. [0 ; 5]", optional=True)],
        [{"ineq": "x^2-3x+2<0"}, {"ineq": "(x-1)/(x+2)>=0"}, {"ineq": "sqrt(x+1)<x-1"}, {"ineq": "|x-2|<=3"},
         {"ineq": "x^3-x>0"}, {"ineq": "ln(x)-1>0"}, {"ineq": "2x+3>x-5"}], ["inéquation", "tableau de signes"])
def inequality(p):
    a, b, op = _parse_ineq(p["ineq"])
    f = sp.together(a - b) if not (a - b).has(sp.Abs) else a - b
    c = new("Résolution d'inéquation", f"{L(a)} {_REL_TXT[op]} {L(b)}")
    add(c, "Inéquation", f"{L(a)} {_REL_TXT[op]} {L(b)}", "On se ramène à l'étude du signe d'une expression : f(x) ⋚ 0.", weight=0.5)
    add(c, "Mise sous forme f(x) ⋚ 0", f"f(x) = {L(sp.factor(f)) if f.is_rational_function(x) else L(f)} {_REL_TXT[op]} 0",
        "On passe tout dans le membre de gauche et on factorise.", weight=1.5)
    dom = _domain(f)
    _raws = [r for r in (dg.raw_expr(t) for t in (normalize_text(p["ineq"]).replace("<=", "<").replace(">=", ">").replace("!=", "<").replace("<", "|").replace(">", "|").split("|"))) if r is not None]
    nat_dom = dg.natural_domain(*_raws) if _raws else sp.S.Reals
    dom = sp.Intersection(dom, nat_dom) if nat_dom != sp.S.Reals else dom
    if dom != sp.S.Reals:
        add(c, "Ensemble de validité", f"D = {S_(dom)}", "On travaille uniquement là où l'expression est définie.", weight=1.5)
    if f.is_rational_function(x) and not f.has(sp.Abs):
        tbl = sign_table_latex(f)
        if tbl:
            add(c, "Tableau de signes", tbl,
                "Le signe de chaque facteur est étudié séparément ; la dernière ligne s'obtient par la règle des signes. La double barre indique une valeur interdite.",
                "\\text{signe d'un produit/quotient} = \\text{règle des signes}", weight=3)
    elif f.has(sp.Abs):
        add(c, "Valeur absolue", "|u| \\le k \\iff -k \\le u \\le k \\quad ; \\quad |u| \\ge k \\iff u \\le -k \\text{ ou } u \\ge k",
            "Pour les cas généraux, on découpe selon le signe de l'expression intérieure.", weight=1)
    elif any(pw.exp.is_Rational and pw.exp.q == 2 for pw in f.atoms(sp.Pow)):
        add(c, "Inéquation irrationnelle", "\\sqrt{u} < v \\iff u \\ge 0,\\ v > 0,\\ u < v^2 \\qquad \\sqrt{u} > v \\iff (v<0 \\text{ et } u\\ge0) \\text{ ou } (v\\ge 0 \\text{ et } u>v^2)",
            "On discute selon le signe du second membre avant d'élever au carré.", weight=2)
    sol = _solve_ineq_set(f, op)
    if p.get("interval", "").strip():
        _iv = parse_interval(p["interval"])
        _cut2 = sp.Intersection(sol, _iv)
        add(c, "Restriction à l'intervalle", f"{S_(sol)} \\cap {S_(_iv)} = {S_(_cut2)}", "On ne garde que ce qui appartient à l'intervalle demandé.", weight=1.5)
        sol = _cut2
    if nat_dom != sp.S.Reals:
        _cut = sp.Intersection(sol, nat_dom)
        if _cut != sol:
            add(c, "Intersection avec le domaine", f"{S_(sol)} \\cap {S_(nat_dom)} = {S_(_cut)}",
                "Les valeurs hors du domaine de l'énoncé initial sont retirées.", weight=1.5)
            sol = _cut
    add(c, "Ensemble des solutions", f"\\mathcal{{S}} = {S_(sol)}", "Lecture du tableau (ou de la résolution) et traduction en intervalles.", weight=3)
    return conclude(c, f"\\mathcal{{S}} = {S_(sol)}")


@solver("ineq_system", CAT, "Mathématiques", "Système d'inéquations (une inconnue)", "3e–Terminale",
        [F("ineqs", "Inéquations (une par ligne)", "2x-1 > 3\nx^2 < 25\nx+4 >= 0", "textarea")],
        [{"ineqs": "2x-1>3\nx^2<25"}], ["système d'inéquations"])
def ineq_system(p):
    lines = [l for l in re.split(r"[\n;]+", p["ineqs"]) if l.strip()]
    if len(lines) < 2:
        raise InputError("Saisissez au moins deux inéquations (une par ligne).")
    c = new("Système d'inéquations", " ; ".join(lines))
    sets = []
    for i, l in enumerate(lines, 1):
        a, b, op = _parse_ineq(l)
        s = _solve_ineq_set(sp.together(a - b), op)
        sets.append(s)
        add(c, f"Inéquation ({i})", f"{L(a)} {_REL_TXT[op]} {L(b)} \\iff x \\in {S_(s)}", "Résolution séparée.", weight=2)
    inter = sets[0]
    for s in sets[1:]:
        inter = sp.Intersection(inter, s)
    inter = sp.simplify(inter) if inter != sp.EmptySet else inter
    add(c, "Intersection des ensembles", " \\cap ".join(S_(s) for s in sets) + f" = {S_(inter)}",
        "Une solution du système doit vérifier toutes les inéquations à la fois : on prend l'intersection.", weight=2.5)
    return conclude(c, f"\\mathcal{{S}} = {S_(inter)}")


# ----------------------------------------------------------------------------
# Systèmes
# ----------------------------------------------------------------------------

@solver("system", CAT, "Mathématiques", "Système d'équations (linéaire ou non)", "3e–Université",
        [F("eqs", "Équations (une par ligne)", "x + y + z = 6\nx - y + z = 2\n2x + y - z = 1", "textarea",
           hint="plusieurs inconnues possibles ; non linéaire accepté")],
        [{"eqs": "x+y=5\nx-y=1"}, {"eqs": "x+y+z=6\nx-y+z=2\n2x+y-z=1"}, {"eqs": "x^2+y^2=25\nx+y=7"},
         {"eqs": "x+2y=3\n2x+4y=6"}, {"eqs": "x+y=1\nx+y=2"}], ["système", "gauss", "cramer"])
def system(p):
    lines = [l for l in re.split(r"[\n;]+", p["eqs"]) if l.strip()]
    eqs = []
    for l in lines:
        a, b = _split_eq(l)
        eqs.append(sp.Eq(a, b))
    syms = sorted(set().union(*[e.free_symbols for e in eqs]), key=lambda s: s.name)
    if not syms:
        raise InputError("Aucune inconnue détectée.")
    c = new("Système d'équations", " ; ".join(lines))
    add(c, "Système", "\\begin{cases} " + " \\\\ ".join(L(e) for e in eqs) + " \\end{cases}",
        f"{len(eqs)} équation(s), {len(syms)} inconnue(s) : {', '.join(s.name for s in syms)}.", weight=0.5)
    exprs = [e.lhs - e.rhs for e in eqs]
    linear = all(sp.Poly(e, *syms).total_degree() <= 1 for e in exprs)
    if linear:
        A, B = sp.linear_eq_to_matrix(exprs, syms)
        aug = A.row_join(B)
        add(c, "Écriture matricielle", f"{L(A)} {L(sp.Matrix(syms))} = {L(B)}",
            "Un système linéaire s'écrit AX = B.", weight=1)
        rref, piv = aug.rref()
        add(c, "Méthode du pivot de Gauss", f"{L(aug)} \\;\\xrightarrow{{\\text{{Gauss-Jordan}}}}\\; {L(rref)}",
            "On échelonne la matrice augmentée par opérations sur les lignes (Lᵢ ← Lᵢ − kLⱼ).",
            "L_i \\leftarrow L_i + \\lambda L_j", weight=2.5)
        rA, rAug = A.rank(), aug.rank()
        if A.is_square and A.det() != 0:
            sol = A.LUsolve(B)
            add(c, "Déterminant", f"\\det A = {L(A.det())} \\neq 0", "Déterminant non nul : le système est de Cramer, solution unique.", weight=1)
            res = "\\left( " + " ; ".join(L(v) for v in sol) + " \\right)"
            add(c, "Solution unique", ", \\quad ".join(f"{s.name} = {L(v)}" for s, v in zip(syms, sol)), "Lecture de la matrice réduite.", weight=2)
            return conclude(c, "\\mathcal{S} = \\left\\{ " + res + " \\right\\}")
        if rA < rAug:
            add(c, "Système incompatible", f"\\operatorname{{rg}}(A) = {rA} < \\operatorname{{rg}}(A|B) = {rAug}",
                "Une ligne du type 0 = c (c ≠ 0) apparaît : aucune solution.", weight=2)
            return conclude(c, "\\mathcal{S} = \\varnothing")
        sol = sp.linsolve((A, B), *syms)
        s0 = list(sol)[0]
        free = sorted(set().union(*[v.free_symbols for v in s0]) & set(syms), key=lambda s: s.name)
        add(c, "Système indéterminé", f"\\operatorname{{rg}}(A) = {rA} < {len(syms)} \\text{{ inconnues}}",
            f"Il y a {len(syms) - rA} paramètre(s) libre(s) : une infinité de solutions.", weight=2)
        res = "\\left( " + " ; ".join(L(v) for v in s0) + " \\right)"
        return conclude(c, f"\\mathcal{{S}} = \\left\\{{ {res} \\;:\\; {', '.join(s.name for s in free)} \\in \\mathbb{{R}} \\right\\}}")
    # non linéaire : substitution
    add(c, "Système non linéaire", "\\text{méthode de substitution}", "On exprime une inconnue grâce à une équation du premier degré, puis on substitue.", weight=1)
    sols = None
    for i, e in enumerate(exprs):
        for s in syms:
            if sp.Poly(e, s).degree() == 1 and all(sp.Poly(e, *[v for v in syms]).degree(v) <= 1 for v in syms if v == s):
                expr_s = sp.solve(e, s)[0]
                add(c, f"Expression de {s.name}", f"{s.name} = {L(expr_s)}", f"Issue de l'équation ({i + 1}).", weight=1.5)
                others = [ee.subs(s, expr_s) for j, ee in enumerate(exprs) if j != i]
                add(c, "Substitution", " \\; ; \\; ".join(L(sp.expand(o)) + " = 0" for o in others),
                    f"On remplace {s.name} dans les autres équations.", weight=2)
                break
        else:
            continue
        break
    try:
        raw = sp.solve(exprs, syms, dict=True)
    except Exception as e:  # noqa: BLE001
        raise InputError("Système non résolu symboliquement : " + str(e)[:80])
    real = [d for d in raw if all(getattr(v, "is_real", True) is not False for v in d.values())]
    tuples = [tuple(d.get(s) for s in syms) for d in real]
    tuples = sorted(set(tuples), key=lambda t_: [float(sp.N(v)) for v in t_])
    add(c, "Solutions", "\\; ; \\;".join("\\left(" + " ; ".join(L(v) for v in t_) + "\\right)" for t_ in tuples) or "\\varnothing",
        "Chaque couple obtenu est vérifié dans toutes les équations.", weight=2.5)
    return conclude(c, "\\mathcal{S} = \\left\\{ " + " \\; ; \\; ".join("\\left(" + " ; ".join(L(v) for v in t_) + "\\right)" for t_ in tuples) + " \\right\\}" if tuples else "\\mathcal{S} = \\varnothing")
