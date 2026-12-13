"""Géométrie : repérage, vecteurs, barycentre, triangles, cercles, quadrilatères, angles orientés, droites."""
from __future__ import annotations

import re
from typing import Dict, List

import sympy as sp

from .pro_common import (shift, F, InputError, L, Lf, P, add, conclude, exact_and_approx, new, num, num_list, pt_L, solver,
                         vec, vec_L, x, y)

CAT = "Géométrie"
OMEGA = "\\Omega"


def _sub(a, b):
    return tuple(sp.simplify(q - p) for p, q in zip(a, b))


def _norm(v):
    return sp.simplify(sp.sqrt(sum(c**2 for c in v)))


def _dot(u, v):
    return sp.simplify(sum(a * b for a, b in zip(u, v)))


def _angle_deg(cosv) -> sp.Expr:
    return sp.simplify(sp.acos(cosv) * 180 / sp.pi)


# ----------------------------------------------------------------------------

@solver("vectors", CAT, "Mathématiques", "Vecteurs : norme, produit scalaire, colinéarité, angle", "2de–Université",
        [F("u", "Vecteur u", "(3 ; 4)"), F("v", "Vecteur v", "(-4 ; 3)")],
        [{"u": "(3;4)", "v": "(-4;3)"}, {"u": "(2;-1;3)", "v": "(1;4;0)"}, {"u": "(2;4)", "v": "(1;2)"}],
        ["vecteur", "produit scalaire", "colinéaire", "orthogonal", "norme"])
def vectors(p):
    u, v = vec(p["u"]), vec(p["v"])
    if len(u) != len(v):
        raise InputError("Les deux vecteurs doivent avoir la même dimension.")
    c = new("Vecteurs", f"\\vec u {L(sp.Matrix(u))},\\ \\vec v {L(sp.Matrix(v))}")
    add(c, "Données", f"\\vec{{u}} {vec_L(u)} \\qquad \\vec{{v}} {vec_L(v)}", "Coordonnées dans un repère orthonormé.", weight=0.5)
    nu, nv = _norm(u), _norm(v)
    add(c, "Normes", f"\\|\\vec u\\| = {L(nu)} \\qquad \\|\\vec v\\| = {L(nv)}",
        "Norme = racine de la somme des carrés des coordonnées.", "\\|\\vec u\\| = \\sqrt{x^2+y^2" + ("+z^2" if len(u) == 3 else "") + "}", weight=1.5)
    s = tuple(a + b for a, b in zip(u, v))
    d = tuple(a - b for a, b in zip(u, v))
    add(c, "Somme et différence", f"\\vec u+\\vec v = {vec_L(s)} \\qquad \\vec u-\\vec v = {vec_L(d)}", "Opérations coordonnée par coordonnée.", weight=1)
    dp = _dot(u, v)
    terms = " + ".join(f"({L(a)})({L(b)})" for a, b in zip(u, v))
    add(c, "Produit scalaire", f"\\vec u\\cdot\\vec v = {terms} = {L(dp)}", "Somme des produits des coordonnées.",
        "\\vec u\\cdot\\vec v = xx'+yy'", weight=2)
    if dp == 0:
        add(c, "Orthogonalité", "\\vec u\\cdot\\vec v = 0 \\Rightarrow \\vec u \\perp \\vec v", "Produit scalaire nul : vecteurs orthogonaux.", weight=1.5)
    if nu != 0 and nv != 0:
        cs = sp.simplify(dp / (nu * nv))
        ang = _angle_deg(cs)
        add(c, "Angle géométrique", f"\\cos\\theta = \\frac{{\\vec u\\cdot\\vec v}}{{\\|\\vec u\\|\\|\\vec v\\|}} = {L(cs)} \\Rightarrow \\theta = {exact_and_approx(ang, 2)}^\\circ",
            "Angle entre les deux vecteurs, compris entre 0° et 180°.", "\\cos\\theta=\\frac{\\vec u\\cdot\\vec v}{\\|\\vec u\\|\\,\\|\\vec v\\|}", weight=2)
    if len(u) == 2:
        det = sp.simplify(u[0] * v[1] - u[1] * v[0])
        add(c, "Déterminant (colinéarité)", f"\\det(\\vec u,\\vec v) = {L(u[0])}\\times{L(v[1])} - {L(u[1])}\\times{L(v[0])} = {L(det)}",
            "Deux vecteurs sont colinéaires si et seulement si leur déterminant est nul.", "xy'-yx'=0 \\iff \\text{colinéaires}", weight=2)
        concl = "\\text{colinéaires}" if det == 0 else "\\text{non colinéaires}"
    else:
        cr = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        add(c, "Produit vectoriel", f"\\vec u\\wedge\\vec v = {vec_L(cr)}", "Il est nul si et seulement si les vecteurs sont colinéaires ; sa norme donne l'aire du parallélogramme.", weight=2)
        concl = "\\text{colinéaires}" if all(q == 0 for q in cr) else "\\text{non colinéaires}"
    return conclude(c, f"\\vec u\\cdot\\vec v = {L(dp)} \\ ;\\ " + concl)


@solver("barycentre", CAT, "Mathématiques", "Barycentre, milieu, distance", "1re–Terminale",
        [F("pts", "Points pondérés (un par ligne : x ; y ; coefficient)", "1 ; 2 ; 2\n4 ; -1 ; 1\n0 ; 5 ; 3", "textarea",
           hint="2 coordonnées + coefficient, ou 3 coordonnées + coefficient")],
        [{"pts": "1;2;2\n4;-1;1\n0;5;3"}, {"pts": "0;0;1\n6;4;1"}], ["barycentre", "isobarycentre", "milieu", "centre de gravité"])
def barycentre(p):
    rows = [vec(l) for l in p["pts"].splitlines() if l.strip()]
    if len(rows) < 2:
        raise InputError("Il faut au moins deux points pondérés.")
    dim = len(rows[0]) - 1
    if any(len(r) != dim + 1 for r in rows):
        raise InputError("Toutes les lignes doivent avoir le même nombre de valeurs.")
    names = "ABCDEFGH"
    c = new("Barycentre", "G = \\operatorname{bar}\\{" + ", ".join(f"({names[i]},{L(r[-1])})" for i, r in enumerate(rows)) + "\\}")
    W = sum(r[-1] for r in rows)
    add(c, "Somme des coefficients", f"\\sum \\alpha_i = {' + '.join(L(r[-1]) for r in rows)} = {L(W)}",
        "Le barycentre existe si et seulement si la somme des coefficients est non nulle.", weight=1.5)
    if W == 0:
        raise InputError("La somme des coefficients est nulle : le barycentre n'existe pas.")
    G = tuple(sp.simplify(sum(r[-1] * r[k] for r in rows) / W) for k in range(dim))
    for k, ax in enumerate("xyz"[:dim]):
        add(c, f"Coordonnée {ax}", f"{ax}_G = \\frac{{" + " + ".join(f"{L(r[-1])}\\times({L(r[k])})" for r in rows) + f"}}{{{L(W)}}} = {L(G[k])}",
            "Moyenne pondérée des coordonnées.", f"x_G=\\frac{{\\sum \\alpha_i x_i}}{{\\sum \\alpha_i}}", weight=2)
    return conclude(c, pt_L("G", G))


@solver("triangle", CAT, "Mathématiques", "Triangle : côtés, angles, nature, aire, centres", "4e–Terminale",
        [F("A", "A", "(0 ; 0)"), F("B", "B", "(4 ; 0)"), F("C", "C", "(1 ; 3)")],
        [{"A": "(0;0)", "B": "(4;0)", "C": "(1;3)"}, {"A": "(0;0)", "B": "(2;0)", "C": "(1;sqrt(3))"}], ["triangle", "isocèle", "équilatéral", "rectangle", "aire"])
def triangle(p):
    A, B, C = vec(p["A"], 2), vec(p["B"], 2), vec(p["C"], 2)
    c = new("Étude d'un triangle", "ABC")
    add(c, "Points", f"{pt_L('A', A)} \\quad {pt_L('B', B)} \\quad {pt_L('C', C)}", "Coordonnées dans un repère orthonormé.", weight=0.5)
    ab, bc, ca = _norm(_sub(A, B)), _norm(_sub(B, C)), _norm(_sub(C, A))
    area = sp.Abs(sp.simplify((B[0] - A[0]) * (C[1] - A[1]) - (B[1] - A[1]) * (C[0] - A[0]))) / 2
    if area == 0:
        raise InputError("Les trois points sont alignés : ce n'est pas un triangle.")
    add(c, "Longueurs des côtés", f"AB = {L(ab)} \\quad BC = {L(bc)} \\quad CA = {L(ca)}",
        "Distance entre deux points.", "AB=\\sqrt{(x_B-x_A)^2+(y_B-y_A)^2}", weight=2)
    s = sorted([(ab**2, "AB"), (bc**2, "BC"), (ca**2, "CA")], key=lambda t_: float(sp.N(t_[0])))
    eq = []
    if ab == bc == ca:
        nat = "équilatéral"
    elif ab == bc or bc == ca or ca == ab:
        nat = "isocèle"
    else:
        nat = "quelconque"
    rect = sp.simplify(s[0][0] + s[1][0] - s[2][0]) == 0
    add(c, "Nature du triangle",
        f"{L(ab**2)},\\ {L(bc**2)},\\ {L(ca**2)}" + (f"\\ ;\\ {L(s[0][0])}+{L(s[1][0])}={L(s[2][0])}" if rect else ""),
        "On compare les carrés des longueurs : égalité de deux côtés (isocèle), des trois (équilatéral), ou Pythagore (rectangle)."
        + (" La réciproque du théorème de Pythagore s'applique." if rect else ""), "BC^2=AB^2+AC^2 \\Rightarrow \\text{rectangle en A}", weight=2)
    angs = []
    for nm, (a1, b1, c1) in {"A": (bc, ab, ca), "B": (ca, ab, bc), "C": (ab, bc, ca)}.items():
        cosv = sp.simplify((b1**2 + c1**2 - a1**2) / (2 * b1 * c1))
        angs.append((nm, _angle_deg(cosv)))
    add(c, "Angles (loi des cosinus)", " \\quad ".join(f"\\widehat{{{n}}} = {exact_and_approx(a, 2)}^\\circ" for n, a in angs),
        "a² = b² + c² − 2bc·cos(Â) ; la somme des angles vaut 180°.", "a^2=b^2+c^2-2bc\\cos\\hat A", weight=2)
    per = sp.simplify(ab + bc + ca)
    add(c, "Périmètre et aire", f"\\mathcal P = {L(per)} \\qquad \\mathcal A = \\frac12\\left|x_{{AB}}\\,y_{{AC}}-y_{{AB}}\\,x_{{AC}}\\right| = {L(area)}",
        "Aire par le déterminant des vecteurs AB et AC.", weight=1.5)
    G = tuple(sp.simplify((A[i] + B[i] + C[i]) / 3) for i in range(2))
    add(c, "Centre de gravité", pt_L("G", G), "Isobarycentre des trois sommets : moyenne des coordonnées.", weight=1)
    # centre du cercle circonscrit
    cx, cy = sp.symbols("cx cy")
    sol = sp.solve([(cx - A[0])**2 + (cy - A[1])**2 - (cx - B[0])**2 - (cy - B[1])**2,
                    (cx - A[0])**2 + (cy - A[1])**2 - (cx - C[0])**2 - (cy - C[1])**2], [cx, cy], dict=True)[0]
    O = (sp.simplify(sol[cx]), sp.simplify(sol[cy]))
    R = _norm(_sub(O, A))
    add(c, "Cercle circonscrit", f"{pt_L('O', O)},\\quad R = {L(R)}", "Le centre est à égale distance des trois sommets (intersection des médiatrices).", weight=1.5)
    return conclude(c, f"\\text{{ABC {nat}" + (" et rectangle" if rect else "") + f"}},\\ \\mathcal A = {L(area)}")


@solver("circle", CAT, "Mathématiques", "Cercle : équation, tangente, intersection avec une droite", "2de–Terminale",
        [F("mode", "Données", "centre et rayon", "select", ["centre et rayon", "trois points", "équation développée", "diamètre"]),
         F("d1", "Donnée 1", "(1 ; 2)", hint="centre / A / équation / A"),
         F("d2", "Donnée 2", "3", hint="rayon / B / — / B", optional=True),
         F("d3", "Donnée 3 (trois points : C)", "", optional=True),
         F("line", "Droite à intersecter (facultatif)", "y = x + 1", optional=True)],
        [{"mode": "centre et rayon", "d1": "(1;2)", "d2": "3", "d3": "", "line": "y = x + 1"},
         {"mode": "trois points", "d1": "(0;0)", "d2": "(4;0)", "d3": "(0;2)", "line": ""},
         {"mode": "équation développée", "d1": "x^2+y^2-4x+6y-12=0", "d2": "", "d3": "", "line": ""},
         {"mode": "diamètre", "d1": "(-1;1)", "d2": "(5;3)", "d3": "", "line": ""}], ["cercle", "tangente", "disque"])
def circle(p):
    mode = p["mode"]
    a, b = sp.symbols("a b")
    c = new("Cercle", "\\mathcal{C}")
    if mode == "centre et rayon":
        O, R = vec(p["d1"], 2), num(p["d2"])
        if R <= 0:
            raise InputError("Le rayon doit être strictement positif.")
    elif mode == "diamètre":
        A_, B_ = vec(p["d1"], 2), vec(p["d2"], 2)
        O = tuple(sp.simplify((A_[i] + B_[i]) / 2) for i in range(2))
        R = _norm(_sub(A_, B_)) / 2
        add(c, "Centre = milieu du diamètre", pt_L(OMEGA, O), "Le centre est le milieu de [AB].", weight=1.5)
        add(c, "Rayon = demi-longueur", f"R = \\frac{{AB}}{{2}} = {L(R)}", "", weight=1.5)
    elif mode == "trois points":
        A_, B_, C_ = vec(p["d1"], 2), vec(p["d2"], 2), vec(p["d3"], 2)
        sol = sp.solve([(a - A_[0])**2 + (b - A_[1])**2 - (a - B_[0])**2 - (b - B_[1])**2,
                        (a - A_[0])**2 + (b - A_[1])**2 - (a - C_[0])**2 - (b - C_[1])**2], [a, b], dict=True)
        if not sol:
            raise InputError("Les trois points sont alignés : pas de cercle.")
        O = (sp.simplify(sol[0][a]), sp.simplify(sol[0][b]))
        R = _norm(_sub(O, A_))
        add(c, "Centre équidistant", "\\Omega A = \\Omega B = \\Omega C", "Le centre est à égale distance des trois points : on résout deux équations linéaires.", weight=2)
        add(c, "Centre et rayon", f"{pt_L(OMEGA, O)},\\quad R = \\Omega A = {L(R)}", "", weight=2)
    else:
        eq = P(p["d1"].split("=")[0]) - (P(p["d1"].split("=")[1]) if "=" in p["d1"] else 0)
        poly = sp.Poly(sp.expand(eq), x, y)
        if poly.coeff_monomial(x**2) != poly.coeff_monomial(y**2) or poly.coeff_monomial(x * y) != 0 or poly.coeff_monomial(x**2) == 0:
            raise InputError("Ce n'est pas l'équation d'un cercle (coefficients de x² et y² égaux, pas de terme xy).")
        k = poly.coeff_monomial(x**2)
        D, E, Fc = poly.coeff_monomial(x) / k, poly.coeff_monomial(y) / k, poly.coeff_monomial(1) / k
        O = (sp.simplify(-D / 2), sp.simplify(-E / 2))
        R2 = sp.simplify(O[0]**2 + O[1]**2 - Fc)
        add(c, "Forme canonique", f"\\left({shift('x', O[0])}\\right)^2 + \\left({shift('y', O[1])}\\right)^2 = {L(R2)}",
            "On complète les carrés : x² + Dx = (x + D/2)² − D²/4.", "x^2+px=\\left(x+\\frac p2\\right)^2-\\frac{p^2}{4}", weight=2.5)
        if R2 <= 0:
            return conclude(c, "\\varnothing" if R2 < 0 else f"\\text{{point }} {pt_L('', O)}", "Rayon² négatif : ensemble vide ; nul : un point.")
        R = sp.sqrt(R2)
        add(c, "Centre et rayon", f"{pt_L(OMEGA, O)},\\quad R = {L(R)}", "Lecture directe de la forme canonique.", weight=2)
    add(c, "Équation du cercle", f"\\left({shift('x', O[0])}\\right)^2 + \\left({shift('y', O[1])}\\right)^2 = {L(sp.simplify(R**2))}",
        "M(x ; y) appartient au cercle ⟺ ΩM = R.", "(x-a)^2+(y-b)^2=R^2", weight=2)
    add(c, "Équation développée", f"{L(sp.expand((x - O[0])**2 + (y - O[1])**2 - R**2))} = 0", "Forme développée.", weight=1)
    if p.get("line", "").strip():
        txt = p["line"]
        l, r = (txt.split("=") + ["0"])[:2]
        g = P(l) - P(r)
        ys = sp.solve(g, y)
        if ys:
            expr = sp.expand((x - O[0])**2 + (ys[0] - O[1])**2 - R**2)
            vs, kind = x, "x"
            sub = {y: ys[0]}
        else:
            xs = sp.solve(g, x)[0]
            expr = sp.expand((xs - O[0])**2 + (y - O[1])**2 - R**2)
            vs, kind, sub = y, "y", {x: xs}
        pol = sp.Poly(expr, vs)
        add(c, "Substitution de la droite", f"{L(expr)} = 0", "On remplace y par son expression dans l'équation du cercle.", weight=2)
        disc = sp.simplify(pol.all_coeffs()[1]**2 - 4 * pol.all_coeffs()[0] * pol.all_coeffs()[2]) if pol.degree() == 2 else None
        if disc is not None:
            sols = sp.solve(expr, vs)
            pts = [(s_, sp.simplify(ys[0].subs(x, s_))) if ys else (sp.simplify(xs.subs(y, s_)), s_) for s_ in sols]
            if disc > 0:
                add(c, "Deux points d'intersection", ", \\ ".join(pt_L("", q) for q in pts), "Δ > 0 : la droite est sécante au cercle.", weight=2)
            elif disc == 0:
                add(c, "Droite tangente", pt_L("T", pts[0]), "Δ = 0 : un seul point commun, la droite est tangente.", weight=2)
            else:
                add(c, "Aucune intersection", "\\Delta < 0", "La droite ne coupe pas le cercle.", weight=2)
    return conclude(c, f"\\mathcal{{C}} : \\left({shift('x', O[0])}\\right)^2 + \\left({shift('y', O[1])}\\right)^2 = {L(sp.simplify(R**2))}")


@solver("quadrilateral", CAT, "Mathématiques", "Quadrilatère : nature à partir de 4 points", "4e–1re",
        [F("A", "A", "(0 ; 0)"), F("B", "B", "(4 ; 1)"), F("C", "C", "(5 ; 4)"), F("D", "D", "(1 ; 3)")],
        [{"A": "(0;0)", "B": "(4;1)", "C": "(5;4)", "D": "(1;3)"}, {"A": "(0;0)", "B": "(2;0)", "C": "(2;2)", "D": "(0;2)"}],
        ["parallélogramme", "losange", "rectangle", "carré", "trapèze", "quadrilatère"])
def quadrilateral(p):
    A, B, C, D = (vec(p[k], 2) for k in "ABCD")
    c = new("Nature d'un quadrilatère ABCD", "ABCD")
    AB, DC, AD, BC = _sub(A, B), _sub(D, C), _sub(A, D), _sub(B, C)
    add(c, "Vecteurs côtés", f"\\overrightarrow{{AB}} = {L(sp.Matrix(AB))},\\ \\overrightarrow{{DC}} = {L(sp.Matrix(DC))}", "On compare les vecteurs opposés.", weight=1)
    para = AB == DC
    sym = "=" if para else "\\neq"
    add(c, "Parallélogramme ?", f"\\overrightarrow{{AB}} {sym} \\overrightarrow{{DC}}",
        "ABCD est un parallélogramme ⟺ AB⃗ = DC⃗ (ou diagonales de même milieu).", weight=2)
    mid1 = tuple(sp.simplify((A[i] + C[i]) / 2) for i in range(2))
    mid2 = tuple(sp.simplify((B[i] + D[i]) / 2) for i in range(2))
    add(c, "Milieux des diagonales", f"{pt_L('I', mid1)} \\quad {pt_L('J', mid2)}", "Dans un parallélogramme, [AC] et [BD] ont le même milieu.", weight=1)
    nature = "quadrilatère quelconque" + (" (trapèze)" if (AB[0] * DC[1] - AB[1] * DC[0] == 0 or AD[0] * BC[1] - AD[1] * BC[0] == 0) else "")
    if para:
        nature = "parallélogramme"
        rect = _dot(AB, AD) == 0
        los = _norm(AB) == _norm(AD)
        add(c, "Angle droit ? côtés consécutifs égaux ?", f"\\overrightarrow{{AB}}\\cdot\\overrightarrow{{AD}} = {L(_dot(AB, AD))} \\quad AB = {L(_norm(AB))},\\ AD = {L(_norm(AD))}",
            "Rectangle : un angle droit. Losange : deux côtés consécutifs égaux. Carré : les deux.", weight=2)
        nature = "carré" if rect and los else "rectangle" if rect else "losange" if los else "parallélogramme"
    return conclude(c, f"ABCD \\text{{ est un {nature}}}")


@solver("oriented_angle", CAT, "Mathématiques", "Angles orientés : mesure principale, trigonométrie", "1re–Terminale",
        [F("mode", "Type", "mesure en radians", "select", ["mesure en radians", "mesure en degrés", "entre deux vecteurs"]),
         F("v1", "Valeur / u", "47π/6"), F("v2", "v (si vecteurs)", "", optional=True)],
        [{"mode": "mesure en radians", "v1": "47π/6", "v2": ""}, {"mode": "mesure en degrés", "v1": "-1110", "v2": ""},
         {"mode": "entre deux vecteurs", "v1": "(1;0)", "v2": "(-1;1)"}], ["angle orienté", "mesure principale", "radian", "congru"])
def oriented_angle(p):
    mode = p["mode"]
    c = new("Angle orienté", "\\theta")
    if mode == "entre deux vecteurs":
        u, v = vec(p["v1"], 2), vec(p["v2"], 2)
        cr = sp.simplify(u[0] * v[1] - u[1] * v[0])
        dt = _dot(u, v)
        th = sp.simplify(sp.atan2(cr, dt))
        add(c, "cos et sin de l'angle (u⃗, v⃗)", f"\\cos\\theta=\\frac{{{L(dt)}}}{{\\|u\\|\\|v\\|}},\\quad \\sin\\theta=\\frac{{{L(cr)}}}{{\\|u\\|\\|v\\|}}",
            "Le produit scalaire donne le cosinus, le déterminant donne le sinus.", "\\cos\\theta=\\frac{u\\cdot v}{\\|u\\|\\|v\\|},\\ \\sin\\theta=\\frac{\\det(u,v)}{\\|u\\|\\|v\\|}", weight=2.5)
        return conclude(c, f"(\\vec u,\\vec v) = {L(th)} \\ [2\\pi] \\;\\approx\\; {Lf(th * 180 / sp.pi, 2)}^\\circ")
    if mode == "mesure en degrés":
        d = num(p["v1"])
        k = sp.floor((d + 180) / 360) if False else sp.ceiling((d - 180) / 360)
        pr = sp.simplify(d - 360 * k)
        add(c, "Réduction modulo 360°", f"{L(d)} = {L(pr)} + 360\\times({L(k)})", "On retranche le multiple de 360° qui ramène dans ]−180° ; 180°].", weight=2.5)
        return conclude(c, f"{L(d)}^\\circ \\equiv {L(pr)}^\\circ\\ [360^\\circ] \\quad \\Longrightarrow \\quad \\text{{mesure principale}} = {L(pr)}^\\circ")
    th = P(p["v1"])
    k = sp.ceiling(sp.simplify((th - sp.pi) / (2 * sp.pi)))
    pr = sp.simplify(th - 2 * sp.pi * k)
    add(c, "Réduction modulo 2π", f"{L(th)} = {L(pr)} + 2\\pi\\times({L(k)})", "On cherche l'entier k tel que la mesure soit dans ]−π ; π].", "\\theta \\equiv \\theta + 2k\\pi", weight=2.5)
    add(c, "Valeurs trigonométriques", f"\\cos = {L(sp.simplify(sp.cos(pr)))},\\quad \\sin = {L(sp.simplify(sp.sin(pr)))}", "Le cosinus et le sinus ne dépendent que de la mesure modulo 2π.", weight=1.5)
    return conclude(c, f"{L(th)} \\equiv {L(pr)}\\ [2\\pi]\\ ;\\ \\text{{mesure principale}} = {L(pr)}")


@solver("lines", CAT, "Mathématiques", "Droites : équation, intersection, distance, parallélisme", "3e–Terminale",
        [F("mode", "Problème", "équation par deux points", "select",
           ["équation par deux points", "intersection de deux droites", "distance point–droite", "perpendiculaire passant par un point"]),
         F("a", "Donnée 1", "(1 ; 2)"), F("b", "Donnée 2", "(3 ; 8)"), F("c", "Donnée 3", "", optional=True)],
        [{"mode": "équation par deux points", "a": "(1;2)", "b": "(3;8)", "c": ""},
         {"mode": "intersection de deux droites", "a": "y=2x+1", "b": "x+y=7", "c": ""},
         {"mode": "distance point–droite", "a": "(2;3)", "b": "3x-4y+5=0", "c": ""},
         {"mode": "perpendiculaire passant par un point", "a": "y=2x+1", "b": "(4;1)", "c": ""}], ["droite", "équation réduite", "pente", "médiatrice"])
def lines(p):
    mode = p["mode"]
    c = new("Droites", "(d)")

    def eq_of(s):
        l, r = s.split("=")
        return sp.expand(P(l) - P(r))
    if mode == "équation par deux points":
        A, B = vec(p["a"], 2), vec(p["b"], 2)
        v = _sub(A, B)
        add(c, "Vecteur directeur", f"\\overrightarrow{{AB}} = {L(sp.Matrix(v))}", "Différence des coordonnées.", weight=1)
        if v[0] == 0:
            return conclude(c, f"x = {L(A[0])}", "Droite verticale.")
        m = sp.simplify(v[1] / v[0])
        h = sp.simplify(A[1] - m * A[0])
        add(c, "Coefficient directeur", f"m = \\frac{{y_B-y_A}}{{x_B-x_A}} = {L(m)}", "Pente de la droite.", "m=\\frac{y_B-y_A}{x_B-x_A}", weight=2)
        add(c, "Ordonnée à l'origine", f"{L(A[1])} = {L(m)}\\times{L(A[0])} + h \\Rightarrow h = {L(h)}", "On utilise un point connu.", weight=2)
        return conclude(c, f"(AB) : y = {L(sp.expand(m * x + h))}")
    if mode == "intersection de deux droites":
        e1, e2 = eq_of(p["a"]), eq_of(p["b"])
        sol = sp.solve([e1, e2], [x, y], dict=True)
        add(c, "Système", f"\\begin{{cases}} {L(e1)} = 0 \\\\ {L(e2)} = 0 \\end{{cases}}", "Le point d'intersection vérifie les deux équations.", weight=1.5)
        if not sol:
            return conclude(c, "\\text{droites parallèles distinctes : aucun point commun}")
        s = sol[0]
        if len(s) < 2:
            return conclude(c, "\\text{droites confondues}")
        return conclude(c, pt_L("I", (s[x], s[y])))
    if mode == "distance point–droite":
        M = vec(p["a"], 2)
        e = eq_of(p["b"])
        pl = sp.Poly(e, x, y)
        A_, B_, C_ = pl.coeff_monomial(x), pl.coeff_monomial(y), pl.coeff_monomial(1)
        d = sp.simplify(sp.Abs(A_ * M[0] + B_ * M[1] + C_) / sp.sqrt(A_**2 + B_**2))
        add(c, "Formule de la distance", f"d = \\frac{{|{L(A_)}\\times{L(M[0])} + ({L(B_)})\\times{L(M[1])} + ({L(C_)})|}}{{\\sqrt{{{L(A_)}^2+{L(B_)}^2}}}} = {exact_and_approx(d)}",
            "Distance d'un point à une droite ax + by + c = 0.", "d=\\frac{|ax_M+by_M+c|}{\\sqrt{a^2+b^2}}", weight=3)
        return conclude(c, f"d = {exact_and_approx(d)}")
    e = eq_of(p["a"])
    pl = sp.Poly(e, x, y)
    A_, B_ = pl.coeff_monomial(x), pl.coeff_monomial(y)
    M = vec(p["b"], 2)
    add(c, "Vecteur normal", f"\\vec n {L(sp.Matrix([A_, B_]))}", "Pour ax + by + c = 0, (a ; b) est normal à la droite.", weight=1.5)
    eqp = sp.expand(B_ * (x - M[0]) - A_ * (y - M[1]))
    return conclude(c, f"{L(eqp)} = 0")


@solver("points_basic", CAT, "Mathématiques", "Repérage : distance, milieu, vecteur AB", "4e–2de",
        [F("mode", "Calcul demandé", "distance AB", "select", ["distance AB", "milieu de [AB]", "vecteur AB"]),
         F("A", "A", "(1 ; 2)"), F("B", "B", "(3 ; 6)")],
        [{"mode": "distance AB", "A": "(1;2)", "B": "(3;6)"}, {"mode": "milieu de [AB]", "A": "(1;2)", "B": "(3;6)"},
         {"mode": "vecteur AB", "A": "(1;2;3)", "B": "(3;6;0)"}], ["distance", "milieu", "vecteur", "coordonnées", "repère", "longueur AB"])
def points_basic(p):
    A, B = vec(p["A"]), vec(p["B"])
    if len(A) != len(B):
        raise InputError("A et B doivent avoir le même nombre de coordonnées.")
    dims = "xyz"[:len(A)]
    c = new("Repérage", "A,\\ B")
    add(c, "Données", f"{pt_L('A', A)} \\qquad {pt_L('B', B)}", "Coordonnées dans un repère orthonormé.", weight=0.5)
    if p["mode"].startswith("distance"):
        d = _norm(_sub(A, B))
        terms = " + ".join(f"\\left({L(B[i])}-{L(A[i]) if not A[i].could_extract_minus_sign() else '(' + L(A[i]) + ')'}\\right)^2" for i in range(len(A)))
        add(c, "Formule de la distance", f"AB = \\sqrt{{{terms}}} = \\sqrt{{{L(sp.simplify(sum((B[i] - A[i]) ** 2 for i in range(len(A)))))}}} = {exact_and_approx(d)}",
            "Dans un repère orthonormé, AB est la racine carrée de la somme des carrés des différences de coordonnées.",
            "AB=\\sqrt{(x_B-x_A)^2+(y_B-y_A)^2}", weight=3)
        return conclude(c, f"AB = {exact_and_approx(d)}")
    if p["mode"].startswith("milieu"):
        M = tuple(sp.simplify((A[i] + B[i]) / 2) for i in range(len(A)))
        for i, ax in enumerate(dims):
            add(c, f"Coordonnée {ax}", f"{ax}_M = \\frac{{{ax}_A + {ax}_B}}{{2}} = \\frac{{{L(A[i])} + {L(B[i]) if not B[i].could_extract_minus_sign() else '(' + L(B[i]) + ')'}}}{{2}} = {L(M[i])}",
                "Moyenne des coordonnées.", "x_M=\\frac{x_A+x_B}{2}", weight=2)
        return conclude(c, pt_L("M", M))
    v = _sub(A, B)
    add(c, "Coordonnées du vecteur", f"\\overrightarrow{{AB}} = \\left({' ; '.join(f'{ax}_B-{ax}_A' for ax in dims)}\\right) = {vec_L(v, '', False)}",
        "On soustrait les coordonnées de l'origine à celles de l'extrémité.", "\\overrightarrow{AB}(x_B-x_A\\ ;\\ y_B-y_A)", weight=3)
    add(c, "Norme", f"\\|\\overrightarrow{{AB}}\\| = AB = {exact_and_approx(_norm(v))}", "La norme du vecteur est la distance AB.", weight=1)
    return conclude(c, vec_L(v, "AB"))
