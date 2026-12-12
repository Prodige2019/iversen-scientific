"""Physique et chimie : mécanique, énergie, moments, torseurs, gaz, thermodynamique, acide-base, dosage, cinétique, optique, électricité."""
from __future__ import annotations

import math
from typing import Dict

import sympy as sp

from .pro_common import F, InputError, L, Lf, Lfix, add, conclude, new, num, solver, vec, vec_L

MECA, THERMO, CHIM, OPT, ELEC = ("Mécanique", "Thermodynamique", "Chimie", "Optique", "Électricité")
MS = "m\\cdot s^{-1}"
MS2 = "m\\cdot s^{-2}"
NM = "N\\cdot m"
RADS = "rad\\cdot s^{-1}"
DEGC = "^\\circ C"
OHM = "\\Omega"
KG = "kg"
SUBJ_P, SUBJ_C = "Physique", "Chimie"


def U(v, unit: str, d: int = 4) -> str:
    return Lf(v, d) + "\\," + "\\mathrm{" + unit + "}"


def _pos(s, name, strict=True):
    v = num(s)
    if (v <= 0 if strict else v < 0):
        raise InputError(f"« {name} » doit être {'strictement ' if strict else ''}positif.")
    return v


def _rad(deg):
    return deg * sp.pi / 180


# ============================================================================
# MÉCANIQUE
# ============================================================================

@solver("incline", MECA, SUBJ_P, "Plan incliné (avec frottements)", "Lycée",
        [F("m", "Masse m (kg)", "5"), F("alpha", "Angle α (°)", "30"), F("mu", "Coefficient de frottement μ", "0.2"),
         F("d", "Distance parcourue d (m)", "4"), F("g", "g (m/s²)", "9.81")],
        [{"m": "5", "alpha": "30", "mu": "0.2", "d": "4", "g": "9.81"}], ["plan incliné", "frottement", "newton", "dynamique"])
def incline(p):
    m, al, mu, d, g = _pos(p["m"], "m"), num(p["alpha"]), num(p["mu"]), _pos(p["d"], "d"), _pos(p["g"], "g")
    if not (0 < al < 90):
        raise InputError("L'angle doit être compris entre 0° et 90°.")
    c = new("Plan incliné", "\\text{Solide glissant sur un plan incliné de } \\alpha")
    add(c, "Bilan des forces", "\\vec P,\\ \\vec R_N,\\ \\vec f", "Poids (vertical), réaction normale (⊥ au plan), frottement (// au plan, opposé au mouvement).", weight=1)
    a_ = al * sp.pi / 180
    N = m * g * sp.cos(a_)
    add(c, "Projection perpendiculaire au plan", f"R_N = mg\\cos\\alpha = {U(N, 'N')}", "Pas d'accélération perpendiculairement au plan.", "\\sum \\vec F=m\\vec a", weight=2)
    f = mu * N
    add(c, "Frottement (lois de Coulomb)", f"f = \\mu R_N = {U(f, 'N')}", "Frottement solide : proportionnel à la réaction normale.", "f=\\mu R_N", weight=1.5)
    acc = g * (sp.sin(a_) - mu * sp.cos(a_))
    add(c, "Projection parallèle au plan : 2e loi de Newton", f"ma = mg\\sin\\alpha - \\mu mg\\cos\\alpha \\Rightarrow a = g(\\sin\\alpha-\\mu\\cos\\alpha) = {U(acc, MS2)}",
        "On projette la relation fondamentale de la dynamique sur l'axe du plan.", weight=3)
    if acc <= 0:
        return conclude(c, "\\text{Le solide ne glisse pas (a} \\leq 0\\text{)}", "Le frottement compense la composante du poids.")
    v = sp.sqrt(2 * acc * d)
    tm = sp.sqrt(2 * d / acc)
    add(c, "Mouvement rectiligne uniformément accéléré", f"v = \\sqrt{{2ad}} = {U(v, MS)} \\qquad t = \\sqrt{{\\tfrac{{2d}}{{a}}}} = {U(tm, 's')}", "Départ sans vitesse initiale.", "v^2=2ad", weight=2.5)
    return conclude(c, f"a = {U(acc, MS2)},\\ v = {U(v, MS)}")


@solver("projectile", MECA, SUBJ_P, "Projectile (tir parabolique)", "Lycée",
        [F("v0", "Vitesse initiale v₀ (m/s)", "20"), F("angle", "Angle de tir (°)", "45"), F("h0", "Hauteur initiale (m)", "0"), F("g", "g (m/s²)", "9.81")],
        [{"v0": "20", "angle": "45", "h0": "0", "g": "9.81"}, {"v0": "10", "angle": "30", "h0": "2", "g": "9.81"}], ["projectile", "parabole", "portée", "chute libre", "tir"])
def projectile(p):
    v0, th, h0, g = _pos(p["v0"], "v₀"), num(p["angle"]), num(p["h0"]), _pos(p["g"], "g")
    a = th * sp.pi / 180
    c = new("Mouvement d'un projectile", "\\text{Tir dans le champ de pesanteur uniforme}")
    add(c, "Équations horaires", f"x(t)=v_0\\cos\\alpha\\,t \\qquad y(t)=-\\tfrac12 g t^2 + v_0\\sin\\alpha\\,t + h_0",
        "Accélération (0 ; −g), intégrée deux fois avec les conditions initiales.", weight=2.5)
    vx, vy = v0 * sp.cos(a), v0 * sp.sin(a)
    ts = sp.symbols("ts")
    roots = sp.solve(sp.Eq(-g * ts**2 / 2 + vy * ts + h0, 0), ts)
    tf = max(roots, key=lambda r: float(sp.N(r)))
    add(c, "Durée du vol (y = 0)", f"t_f = {U(tf, 's')}", "On résout y(t) = 0 et on retient la racine positive.", weight=2)
    rng = vx * tf
    add(c, "Portée", f"x_f = v_0\\cos\\alpha\\,t_f = {U(rng, 'm')}", "Abscisse à l'impact.", weight=1.5)
    tp = vy / g
    hmax = h0 + vy**2 / (2 * g)
    add(c, "Flèche (hauteur maximale)", f"t_s = \\frac{{v_0\\sin\\alpha}}{{g}} = {U(tp, 's')} \\qquad y_{{max}} = {U(hmax, 'm')}", "Au sommet, la vitesse verticale s'annule.", weight=1.5)
    vf = sp.sqrt(vx**2 + (vy - g * tf)**2)
    add(c, "Vitesse à l'impact", f"v_f = {U(vf, MS)}", "Norme du vecteur vitesse en t = t_f.", weight=1)
    return conclude(c, f"t_f={U(tf, 's')},\\ x_f={U(rng, 'm')},\\ y_{{max}}={U(hmax, 'm')}")


@solver("circular", MECA, SUBJ_P, "Mouvement circulaire uniforme", "1re–Terminale",
        [F("r", "Rayon r (m)", "0.5"), F("mode", "Donnée", "période T (s)", "select", ["période T (s)", "vitesse v (m/s)", "fréquence f (Hz)", "tours/minute"]), F("val", "Valeur", "2")],
        [{"r": "0.5", "mode": "période T (s)", "val": "2"}], ["circulaire", "centripète", "vitesse angulaire", "période"])
def circular(p):
    r, v_ = _pos(p["r"], "r"), _pos(p["val"], "valeur")
    mode = p["mode"]
    T = {"période T (s)": v_, "vitesse v (m/s)": 2 * sp.pi * r / v_, "fréquence f (Hz)": 1 / v_, "tours/minute": 60 / v_}[mode]
    c = new("Mouvement circulaire uniforme", "r")
    add(c, "Période", f"T = {U(T, 's')},\\quad f = \\frac1T = {U(1 / T, 'Hz')}", "Durée d'un tour.", weight=1)
    w = 2 * sp.pi / T
    v = w * r
    add(c, "Vitesse angulaire et linéaire", f"\\omega = \\frac{{2\\pi}}{{T}} = {U(w, RADS)} \\qquad v = \\omega r = {U(v, MS)}", "v = ωr.", "v=\\omega r", weight=2)
    ac = v**2 / r
    add(c, "Accélération centripète", f"a_c = \\frac{{v^2}}{{r}} = \\omega^2 r = {U(ac, MS2)}", "Dirigée vers le centre, de norme v²/r.", "a_c=\\frac{v^2}{r}", weight=2.5)
    return conclude(c, f"\\omega = {Lf(w)}\\ \\mathrm{{rad/s}},\\ v = {U(v, MS)},\\ a_c = {U(ac, MS2)}")


@solver("newton2", MECA, SUBJ_P, "Somme de forces et 2ᵉ loi de Newton", "Lycée",
        [F("forces", "Forces (une par ligne : intensité N ; angle ° avec l'axe Ox)", "10 ; 0\n6 ; 90\n4 ; 180", "textarea"), F("m", "Masse m (kg)", "2")],
        [{"forces": "10;0\n6;90\n4;180", "m": "2"}], ["newton", "résultante", "forces", "deuxième loi", "fondamental"])
def newton2(p):
    m = _pos(p["m"], "m")
    rows = [vec(l, 2) for l in p["forces"].splitlines() if l.strip()]
    c = new("2ᵉ loi de Newton", "\\sum \\vec F = m\\vec a")
    comps = []
    for i, (F_, ang) in enumerate(rows, 1):
        a = ang * sp.pi / 180
        comps.append((sp.simplify(F_ * sp.cos(a)), sp.simplify(F_ * sp.sin(a))))
    add(c, "Composantes de chaque force", " \\quad ".join(f"\\vec F_{{{i}}} \\left({Lf(a)} ; {Lf(b)}\\right)" for i, (a, b) in enumerate(comps, 1)),
        "Fx = F cos θ, Fy = F sin θ.", weight=2)
    Rx, Ry = sum(a for a, _ in comps), sum(b for _, b in comps)
    add(c, "Résultante", f"\\vec R \\left({Lf(Rx)} ; {Lf(Ry)}\\right),\\quad \\|\\vec R\\| = {U(sp.sqrt(Rx**2 + Ry**2), 'N')}", "Somme vectorielle des forces.", weight=2)
    a_ = sp.Matrix([Rx, Ry]) / m
    add(c, "Accélération", f"\\vec a = \\frac{{\\sum\\vec F}}{{m}} = \\left({Lf(a_[0])} ; {Lf(a_[1])}\\right)\\ \\mathrm{{m/s^2}},\\quad a = {U(sp.sqrt(a_[0]**2 + a_[1]**2), MS2)}",
        "Seconde loi de Newton.", "\\sum\\vec F=m\\vec a", weight=3)
    if abs(float(Rx)) < 1e-12 and abs(float(Ry)) < 1e-12:
        add(c, "Équilibre", "\\sum \\vec F = \\vec 0", "Principe d'inertie : mouvement rectiligne uniforme ou repos.", weight=1)
    return conclude(c, f"a = {U(sp.sqrt(a_[0]**2 + a_[1]**2), MS2)}")


@solver("energy", MECA, SUBJ_P, "Énergies : cinétique, potentielle, théorème de l'énergie mécanique", "Lycée",
        [F("m", "Masse m (kg)", "2"), F("vi", "Vitesse initiale (m/s)", "0"), F("hi", "Altitude initiale (m)", "10"),
         F("hf", "Altitude finale (m)", "0"), F("W", "Travail des forces non conservatives (J)", "-20"), F("g", "g (m/s²)", "9.81")],
        [{"m": "2", "vi": "0", "hi": "10", "hf": "0", "W": "-20", "g": "9.81"}], ["énergie", "cinétique", "potentielle", "mécanique", "théorème"])
def energy(p):
    m, vi, hi, hf, W, g = _pos(p["m"], "m"), num(p["vi"]), num(p["hi"]), num(p["hf"]), num(p["W"]), _pos(p["g"], "g")
    c = new("Énergie mécanique", "E_m = E_c + E_p")
    Ec1, Ep1 = m * vi**2 / 2, m * g * hi
    add(c, "État initial", f"E_{{c,i}} = \\tfrac12 m v_i^2 = {U(Ec1, 'J')} \\quad E_{{p,i}} = mgh_i = {U(Ep1, 'J')}", "Énergie cinétique et énergie potentielle de pesanteur.", "E_c=\\tfrac12mv^2,\\ E_p=mgh", weight=2)
    Ep2 = m * g * hf
    add(c, "Théorème de l'énergie mécanique", f"E_{{m,f}} - E_{{m,i}} = W_{{nc}} \\Rightarrow E_{{c,f}} = E_{{c,i}} + E_{{p,i}} - E_{{p,f}} + W_{{nc}}", "La variation d'énergie mécanique est égale au travail des forces non conservatives.", weight=2.5)
    Ec2 = Ec1 + Ep1 - Ep2 + W
    if Ec2 < 0:
        raise InputError("Énergie cinétique finale négative : le mouvement décrit est impossible.")
    vf = sp.sqrt(2 * Ec2 / m)
    add(c, "Résultat", f"E_{{c,f}} = {U(Ec2, 'J')} \\Rightarrow v_f = \\sqrt{{\\tfrac{{2E_{{c,f}}}}{{m}}}} = {U(vf, MS)}", "On remonte à la vitesse.", weight=3)
    return conclude(c, f"v_f = {U(vf, MS)}")


@solver("work_power", MECA, SUBJ_P, "Travail et puissance d'une force", "3e–Lycée",
        [F("F", "Force F (N)", "50"), F("d", "Déplacement d (m)", "12"), F("angle", "Angle (F⃗, déplacement) en °", "30"), F("t", "Durée t (s) (facultatif)", "4", optional=True)],
        [{"F": "50", "d": "12", "angle": "30", "t": "4"}], ["travail", "puissance", "watt", "joule"])
def work_power(p):
    F_, d, th = num(p["F"]), num(p["d"]), num(p["angle"])
    c = new("Travail et puissance", "W = Fd\\cos\\theta")
    W = F_ * d * sp.cos(th * sp.pi / 180)
    add(c, "Travail", f"W = F\\,d\\,\\cos\\theta = {U(W, 'J')}", "Moteur si θ < 90°, résistant si θ > 90°, nul si θ = 90°.", "W_{AB}(\\vec F)=\\vec F\\cdot\\overrightarrow{AB}", weight=3)
    if p.get("t", "").strip():
        t = _pos(p["t"], "t")
        add(c, "Puissance moyenne", f"P = \\frac{{W}}{{t}} = {U(W / t, 'W')}", "Travail par unité de temps.", "P=\\frac Wt", weight=2)
    return conclude(c, f"W = {U(W, 'J')}")


@solver("moment_force", MECA, SUBJ_P, "Moment d'une force, équilibre d'un levier", "Lycée",
        [F("mode", "Problème", "moment d'une force", "select", ["moment d'une force", "équilibre (théorème des moments)"]),
         F("F1", "F₁ (N)", "40"), F("d1", "Bras de levier d₁ (m) ou distance au pivot", "0.5"), F("angle", "Angle entre F⃗ et le bras (°)", "90"),
         F("d2", "d₂ (m) (équilibre)", "0.8", optional=True)],
        [{"mode": "moment d'une force", "F1": "40", "d1": "0.5", "angle": "90", "d2": ""},
         {"mode": "équilibre (théorème des moments)", "F1": "40", "d1": "0.5", "angle": "90", "d2": "0.8"}], ["moment", "levier", "bras de levier", "équilibre"])
def moment_force(p):
    F1, d1, th = num(p["F1"]), num(p["d1"]), num(p["angle"])
    c = new("Moment d'une force", "\\mathcal{M}_\\Delta(\\vec F) = \\pm F\\,d")
    m1 = F1 * d1 * sp.sin(th * sp.pi / 180)
    add(c, "Moment par rapport à l'axe", f"\\mathcal M = F\\,d\\sin\\theta = {U(m1, NM)}", "Le bras de levier est la distance de l'axe à la droite d'action : d⊥ = d sin θ.", "\\mathcal M=F\\times d_\\perp", weight=3)
    if p["mode"].startswith("équilibre"):
        d2 = _pos(p["d2"], "d₂")
        F2 = m1 / d2
        add(c, "Équilibre de rotation", f"\\sum \\mathcal M = 0 \\Rightarrow F_2 d_2 = \\mathcal M_1 \\Rightarrow F_2 = \\frac{{{Lf(m1)}}}{{{Lf(d2)}}} = {U(F2, 'N')}",
            "À l'équilibre, la somme algébrique des moments est nulle.", "\\sum\\mathcal M_\\Delta(\\vec F_i)=0", weight=3)
        return conclude(c, f"F_2 = {U(F2, 'N')}")
    return conclude(c, f"\\mathcal M = {U(m1, NM)}")


@solver("torseur", MECA, SUBJ_P, "Torseur : moment en un autre point, invariants, axe central", "Université / CPGE",
        [F("R", "Résultante R⃗ (3 composantes)", "(2 ; 0 ; 1)"), F("A", "Point A", "(0 ; 0 ; 0)"), F("MA", "Moment en A : M⃗_A", "(1 ; 3 ; -2)"), F("B", "Point B", "(1 ; 2 ; 0)")],
        [{"R": "(2;0;1)", "A": "(0;0;0)", "MA": "(1;3;-2)", "B": "(1;2;0)"}], ["torseur", "moment", "axe central", "glisseur", "couple", "résultante"])
def torseur(p):
    R, A, MA, B = (vec(p[k], 3) for k in ("R", "A", "MA", "B"))
    Rv, Mv = sp.Matrix(R), sp.Matrix(MA)
    BA = sp.Matrix(A) - sp.Matrix(B)
    c = new("Torseur", "\\{\\mathcal T\\}_A = \\left\\{ \\vec R \\; ; \\; \\vec M_A \\right\\}")
    add(c, "Données", f"\\vec R = {vec_L(R, '', False)} \\quad \\vec M_A = {vec_L(MA, '', False)}", "Éléments de réduction en A.", weight=0.5)
    MB = Mv + BA.cross(Rv)
    add(c, "Relation de changement de point", f"\\vec M_B = \\vec M_A + \\overrightarrow{{BA}} \\wedge \\vec R = {vec_L(list(Mv), '', False)} + {vec_L(list(BA), '', False)}\\wedge {vec_L(R, '', False)} = {vec_L(list(MB), '', False)}",
        "La résultante est un invariant ; le moment change avec le point.", "\\vec M_B=\\vec M_A+\\overrightarrow{BA}\\wedge\\vec R", weight=3.5)
    inv = sp.simplify(Rv.dot(Mv))
    add(c, "Invariant scalaire", f"\\vec R\\cdot\\vec M_A = \\vec R\\cdot\\vec M_B = {L(inv)}", "Le produit scalaire R·M est le même en tout point.", weight=2)
    if Rv == sp.zeros(3, 1):
        return conclude(c, "\\text{Couple : } \\vec M \\text{ uniforme}")
    n2 = sp.simplify(Rv.dot(Rv))
    if inv == 0:
        kind = "glisseur"
        add(c, "Nature", "\\vec R\\cdot\\vec M = 0,\\ \\vec R\\neq\\vec 0 \\Rightarrow \\text{glisseur}", "Il existe une droite (axe central) où le moment est nul.", weight=1.5)
    else:
        kind = "torseur quelconque"
        add(c, "Nature", f"\\vec R\\cdot\\vec M \\neq 0 \\Rightarrow \\text{{torseur quelconque}},\\quad \\text{{pas}} = \\frac{{\\vec R\\cdot\\vec M}}{{\\|\\vec R\\|^2}} = {L(sp.simplify(inv / n2))}",
            "Moment minimal colinéaire à R.", weight=1.5)
    P0 = sp.Matrix(A) + Rv.cross(Mv) / n2
    add(c, "Axe central", f"\\overrightarrow{{AP}} = \\frac{{\\vec R\\wedge\\vec M_A}}{{\\|\\vec R\\|^2}} + \\lambda\\vec R \\;\\Rightarrow\\; P_0 = {vec_L(list(P0), '', False)},\\ \\text{{direction }}\\vec R",
        "Ensemble des points où le moment est colinéaire à la résultante.", "\\overrightarrow{AP}=\\frac{\\vec R\\wedge\\vec M_A}{R^2}+\\lambda\\vec R", weight=2.5)
    return conclude(c, f"\\vec M_B = {vec_L(list(MB), '', False)},\\ \\text{{{kind}}}")


@solver("gravitation", MECA, SUBJ_P, "Gravitation et satellites", "Terminale–Université",
        [F("M", "Masse de l'astre M (kg)", "5.97e24"), F("r", "Rayon de l'orbite r (m)", "6.771e6")],
        [{"M": "5.97e24", "r": "6.771e6"}], ["gravitation", "satellite", "kepler", "orbite"])
def gravitation(p):
    M, r = _pos(p["M"], "M"), _pos(p["r"], "r")
    G = sp.Rational("6.674") * sp.Integer(10) ** -11
    c = new("Mouvement d'un satellite", "G")
    add(c, "Force gravitationnelle", f"F = \\frac{{GMm}}{{r^2}},\\quad g(r) = \\frac{{GM}}{{r^2}} = {U(G * M / r**2, MS2)}", "Loi de gravitation universelle (G = 6,674·10⁻¹¹ SI).", weight=2)
    v = sp.sqrt(G * M / r)
    add(c, "Vitesse orbitale (orbite circulaire)", f"v = \\sqrt{{\\frac{{GM}}{{r}}}} = {U(v, MS)}", "La gravitation joue le rôle de force centripète.", weight=3)
    T = 2 * sp.pi * sp.sqrt(r**3 / (G * M))
    add(c, "Période (3ᵉ loi de Kepler)", f"T = 2\\pi\\sqrt{{\\frac{{r^3}}{{GM}}}} = {U(T, 's')} = {Lf(T / 60, 4)}\\ \\mathrm{{min}}", "T²/r³ = 4π²/GM.", "\\frac{T^2}{r^3}=\\frac{4\\pi^2}{GM}", weight=2.5)
    return conclude(c, f"v = {U(v, MS)},\\ T = {U(T, 's')}")


# ============================================================================
# THERMODYNAMIQUE
# ============================================================================

R_GAS = sp.Rational("8.314")


@solver("ideal_gas", THERMO, SUBJ_P, "Gaz parfait PV = nRT", "1re–Université",
        [F("unknown", "Inconnue", "V (m³)", "select", ["P (Pa)", "V (m³)", "n (mol)", "T (K)"]),
         F("P", "P (Pa)", "101325", optional=True), F("V", "V (m³)", "", optional=True), F("n", "n (mol)", "1", optional=True), F("T", "T (K)", "273.15", optional=True)],
        [{"unknown": "V (m³)", "P": "101325", "V": "", "n": "1", "T": "273.15"}], ["gaz parfait", "pv=nrt", "pression", "volume"])
def ideal_gas(p):
    u = p["unknown"].split()[0]
    vals = {k: (num(p[k]) if p.get(k, "").strip() else None) for k in "PVnT"}
    if vals[u] is not None and False:
        pass
    others = {k: v for k, v in vals.items() if k != u}
    if any(v is None for v in others.values()):
        raise InputError("Renseignez les trois autres grandeurs.")
    for k, v in others.items():
        if v <= 0:
            raise InputError(f"{k} doit être strictement positif.")
    c = new("Loi des gaz parfaits", "PV = nRT")
    add(c, "Loi", "PV = nRT,\\quad R = 8{,}314\\ \\mathrm{J\\cdot mol^{-1}\\cdot K^{-1}}", "Toutes les grandeurs en unités SI (Pa, m³, mol, K).", weight=1)
    P, V, n, T = vals["P"], vals["V"], vals["n"], vals["T"]
    res = {"P": lambda: n * R_GAS * T / V, "V": lambda: n * R_GAS * T / P, "n": lambda: P * V / (R_GAS * T), "T": lambda: P * V / (n * R_GAS)}[u]()
    unit = {"P": "Pa", "V": "m^3", "n": "mol", "T": "K"}[u]
    add(c, f"Calcul de {u}", f"{u} = {U(res, unit)}", "On isole l'inconnue.", weight=3)
    return conclude(c, f"{u} = {U(res, unit)}")


@solver("adiabatic", THERMO, SUBJ_P, "Transformation adiabatique réversible (loi de Laplace)", "CPGE–Université",
        [F("P1", "P₁ (Pa)", "100000"), F("V1", "V₁ (m³)", "0.002"), F("V2", "V₂ (m³)", "0.001"), F("gamma", "γ = Cp/Cv", "1.4"), F("T1", "T₁ (K) (facultatif)", "300", optional=True)],
        [{"P1": "100000", "V1": "0.002", "V2": "0.001", "gamma": "1.4", "T1": "300"}], ["adiabatique", "laplace", "gamma", "compression", "détente"])
def adiabatic(p):
    P1, V1, V2, ga = _pos(p["P1"], "P₁"), _pos(p["V1"], "V₁"), _pos(p["V2"], "V₂"), num(p["gamma"])
    if ga <= 1:
        raise InputError("γ doit être supérieur à 1.")
    c = new("Transformation adiabatique réversible", "PV^\\gamma = \\mathrm{cte}")
    add(c, "Loi de Laplace", "P_1V_1^\\gamma = P_2V_2^\\gamma", "Pour un gaz parfait subissant une transformation adiabatique et réversible.", "PV^\\gamma=\\text{cte}", weight=1.5)
    P2 = P1 * (V1 / V2) ** ga
    add(c, "Pression finale", f"P_2 = P_1\\left(\\frac{{V_1}}{{V_2}}\\right)^\\gamma = {U(P2, 'Pa')}", "", weight=3)
    W = (P2 * V2 - P1 * V1) / (ga - 1)
    add(c, "Travail reçu et variation d'énergie interne", f"W = \\frac{{P_2V_2-P_1V_1}}{{\\gamma-1}} = {U(W, 'J')} = \\Delta U \\qquad Q = 0",
        "Sans échange de chaleur, ΔU = W (premier principe).", "\\Delta U=W+Q,\\ Q=0", weight=3)
    res = f"P_2 = {U(P2, 'Pa')},\\ W = {U(W, 'J')}"
    if p.get("T1", "").strip():
        T1 = _pos(p["T1"], "T₁")
        T2 = T1 * (V1 / V2) ** (ga - 1)
        add(c, "Température finale", f"T_2 = T_1\\left(\\frac{{V_1}}{{V_2}}\\right)^{{\\gamma-1}} = {U(T2, 'K')}", "T V^{γ−1} = constante.", "TV^{\\gamma-1}=\\text{cte}", weight=2)
        res += f",\\ T_2 = {U(T2, 'K')}"
    return conclude(c, res)


@solver("calorimetry", THERMO, SUBJ_P, "Calorimétrie : équilibre thermique de deux corps", "3e–Lycée",
        [F("m1", "m₁ (g)", "200"), F("c1", "c₁ (J/g/K)", "4.18"), F("T1", "T₁ (°C)", "80"), F("m2", "m₂ (g)", "300"), F("c2", "c₂ (J/g/K)", "4.18"), F("T2", "T₂ (°C)", "20")],
        [{"m1": "200", "c1": "4.18", "T1": "80", "m2": "300", "c2": "4.18", "T2": "20"}], ["calorimétrie", "mélange", "équilibre thermique", "chaleur"])
def calorimetry(p):
    m1, c1, T1, m2, c2, T2 = (num(p[k]) for k in ("m1", "c1", "T1", "m2", "c2", "T2"))
    c = new("Équilibre thermique", "Q_1 + Q_2 = 0")
    add(c, "Conservation de l'énergie", "m_1c_1(T_f-T_1) + m_2c_2(T_f-T_2) = 0", "Système isolé : la chaleur perdue par l'un est gagnée par l'autre.", "Q=mc\\Delta T", weight=2)
    Tf = sp.simplify((m1 * c1 * T1 + m2 * c2 * T2) / (m1 * c1 + m2 * c2))
    add(c, "Température d'équilibre", f"T_f = \\frac{{m_1c_1T_1+m_2c_2T_2}}{{m_1c_1+m_2c_2}} = {U(Tf, DEGC)}", "", weight=3)
    return conclude(c, f"T_f = {U(Tf, DEGC)}")


# ============================================================================
# CHIMIE
# ============================================================================

def _log10(v):
    return sp.log(v, 10)


@solver("ph_strong", CHIM, SUBJ_C, "pH d'un acide fort / d'une base forte", "Lycée",
        [F("kind", "Espèce", "acide fort", "select", ["acide fort", "base forte"]), F("c", "Concentration c (mol/L)", "0.01")],
        [{"kind": "acide fort", "c": "0.01"}, {"kind": "base forte", "c": "0.001"}], ["ph", "acide fort", "base forte", "ph acide"])
def ph_strong(p):
    cc = _pos(p["c"], "c")
    c = new("pH d'une solution", "pH")
    if p["kind"] == "acide fort":
        add(c, "Réaction totale", "AH + H_2O \\to A^- + H_3O^+", "Un acide fort réagit totalement avec l'eau : [H₃O⁺] = c.", weight=1.5)
        pH = -_log10(cc)
        add(c, "pH", f"pH = -\\log[H_3O^+] = -\\log\\left({L(cc)}\\right) = {Lfix(pH, 2)}", "", "pH=-\\log[H_3O^+]", weight=3)
    else:
        add(c, "Réaction totale", "B + H_2O \\to BH^+ + HO^-", "Une base forte libère totalement HO⁻ : [HO⁻] = c.", weight=1.5)
        pH = 14 + _log10(cc)
        add(c, "pH", f"pH = 14 + \\log[HO^-] = 14 + \\log\\left({L(cc)}\\right) = {Lfix(pH, 2)}", "À 25 °C, pKₑ = 14.", "pH=14+\\log[HO^-]", weight=3)
    return conclude(c, f"pH = {Lfix(pH, 2)}")


@solver("ph_weak", CHIM, SUBJ_C, "pH d'un acide faible / d'une base faible", "Terminale–Université",
        [F("kind", "Espèce", "acide faible", "select", ["acide faible", "base faible"]), F("pKa", "pKa du couple", "4.75"), F("c", "Concentration c (mol/L)", "0.1")],
        [{"kind": "acide faible", "pKa": "4.75", "c": "0.1"}, {"kind": "base faible", "pKa": "9.25", "c": "0.05"}], ["acide faible", "base faible", "pka", "ka", "ammoniac", "éthanoïque"])
def ph_weak(p):
    pKa, cc = num(p["pKa"]), _pos(p["c"], "c")
    Ka = sp.Integer(10) ** (-pKa)
    c = new("pH d'un acide/une base faible", "pH")
    if p["kind"] == "acide faible":
        add(c, "Équilibre", "AH + H_2O \\rightleftharpoons A^- + H_3O^+ \\qquad K_a = \\frac{[A^-][H_3O^+]}{[AH]}", "Réaction limitée : il faut exploiter la constante d'acidité.", weight=1.5)
        h = (-Ka + sp.sqrt(Ka**2 + 4 * Ka * cc)) / 2
        add(c, "Résolution exacte", f"h^2 + K_ah - K_ac = 0 \\Rightarrow h = \\frac{{-K_a+\\sqrt{{K_a^2+4K_ac}}}}{{2}} = {Lf(h, 4)}\\ \\mathrm{{mol/L}}",
            "Avec [A⁻] = [H₃O⁺] = h et [AH] = c − h.", weight=3)
        pH = -_log10(h)
        approx = (pKa - _log10(cc)) / 2
        tau = h / cc
        add(c, "pH", f"pH = -\\log h = {Lfix(pH, 2)}", "", weight=2.5)
        add(c, "Approximation usuelle", f"pH \\approx \\tfrac12(pK_a - \\log c) = {Lf(approx, 3)} \\qquad \\tau = \\frac{{h}}{{c}} = {Lf(tau, 3)}",
            "Valable si l'acide est peu dissocié (τ < 5 %).", "pH\\approx\\tfrac12(pK_a-\\log c)", weight=1)
    else:
        add(c, "Équilibre", "B + H_2O \\rightleftharpoons BH^+ + HO^-", "Pour une base faible B de couple BH⁺/B (pKa donné).", weight=1.5)
        Kb = sp.Integer(10) ** (pKa - 14)
        oh = (-Kb + sp.sqrt(Kb**2 + 4 * Kb * cc)) / 2
        pH = 14 + _log10(oh)
        add(c, "Résolution exacte", f"K_b = 10^{{pK_a-14}},\\ [HO^-] = \\frac{{-K_b+\\sqrt{{K_b^2+4K_bc}}}}{{2}} = {Lf(oh, 4)}\\ \\mathrm{{mol/L}}", "", weight=3)
        add(c, "pH", f"pH = 14 + \\log[HO^-] = {Lfix(pH, 2)}", "", weight=2.5)
    return conclude(c, f"pH = {Lfix(pH, 2)}")


@solver("buffer", CHIM, SUBJ_C, "Solution tampon (Henderson–Hasselbalch)", "Terminale–Université",
        [F("pKa", "pKa", "4.75"), F("base", "[A⁻] (mol/L) ou quantité de base", "0.2"), F("acid", "[AH] (mol/L) ou quantité d'acide", "0.1")],
        [{"pKa": "4.75", "base": "0.2", "acid": "0.1"}], ["tampon", "henderson", "hasselbalch"])
def buffer(p):
    pKa, b, a = num(p["pKa"]), _pos(p["base"], "base"), _pos(p["acid"], "acide")
    c = new("Solution tampon", "pH = pK_a + \\log\\frac{[A^-]}{[AH]}")
    pH = pKa + _log10(b / a)
    add(c, "Relation de Henderson–Hasselbalch", f"pH = {L(pKa)} + \\log\\frac{{{L(b)}}}{{{L(a)}}} = {Lfix(pH, 2)}", "Valable quand l'acide et sa base conjuguée sont en quantités du même ordre.",
        "pH=pK_a+\\log\\frac{[A^-]}{[AH]}", weight=3.5)
    return conclude(c, f"pH = {Lfix(pH, 2)}")


@solver("titration", CHIM, SUBJ_C, "Dosage acide-base : équivalence et pH", "Terminale–Université",
        [F("acid", "Acide dosé", "acide fort", "select", ["acide fort", "acide faible"]), F("pKa", "pKa (si acide faible)", "4.75", optional=True),
         F("Ca", "Cₐ (mol/L)", "0.10"), F("Va", "Vₐ (mL)", "20"), F("Cb", "C_b base forte (mol/L)", "0.10"), F("Vb", "V_b versé (mL)", "10")],
        [{"acid": "acide fort", "pKa": "", "Ca": "0.10", "Va": "20", "Cb": "0.10", "Vb": "10"}, {"acid": "acide faible", "pKa": "4.75", "Ca": "0.10", "Va": "20", "Cb": "0.10", "Vb": "10"}],
        ["dosage", "titrage", "équivalence", "neutralisation", "titration"])
def titration(p):
    Ca, Va, Cb, Vb = _pos(p["Ca"], "Cₐ"), _pos(p["Va"], "Vₐ"), _pos(p["Cb"], "C_b"), num(p["Vb"])
    if Vb < 0:
        raise InputError("Le volume versé est positif ou nul.")
    c = new("Dosage acide-base", "n_a = n_b \\text{ à l'équivalence}")
    veq = Ca * Va / Cb
    add(c, "Volume équivalent", f"V_{{eq}} = \\frac{{C_aV_a}}{{C_b}} = {Lf(veq, 4)}\\ \\mathrm{{mL}}", "À l'équivalence, les réactifs ont été introduits en proportions stœchiométriques.", "C_aV_a=C_bV_{eq}", weight=3)
    na, nb = Ca * Va, Cb * Vb  # mmol
    Vt = Va + Vb
    strong = p["acid"] == "acide fort"
    if strong:
        if nb < na:
            pH = -_log10((na - nb) / Vt)
            expl = "Avant l'équivalence : il reste de l'acide fort, [H₃O⁺] = (nₐ − n_b)/V_total."
        elif nb == na:
            pH = sp.Integer(7)
            expl = "À l'équivalence : solution neutre (Na⁺ et Cl⁻ indifférents), pH = 7 à 25 °C."
        else:
            pH = 14 + _log10((nb - na) / Vt)
            expl = "Après l'équivalence : excès de HO⁻, [HO⁻] = (n_b − nₐ)/V_total."
    else:
        pKa = num(p["pKa"])
        if nb == 0:
            h = (-sp.Integer(10) ** (-pKa) + sp.sqrt(sp.Integer(10) ** (-2 * pKa) + 4 * sp.Integer(10) ** (-pKa) * Ca * 1)) / 2
            pH = -_log10(h)
            expl = "Avant tout ajout : acide faible seul."
        elif nb < na:
            pH = pKa + _log10(nb / (na - nb))
            expl = "Avant l'équivalence : mélange tampon, pH = pKa + log(n_b/(nₐ − n_b)) ; à la demi-équivalence pH = pKa."
        elif nb == na:
            cb_ = na / Vt
            pH = 7 + (pKa + _log10(cb_)) / 2
            expl = "À l'équivalence : base faible A⁻ seule, pH = ½(pKe + pKa + log c) > 7."
        else:
            pH = 14 + _log10((nb - na) / Vt)
            expl = "Après l'équivalence : l'excès de HO⁻ impose le pH."
    add(c, f"pH après ajout de {Lf(Vb, 3)} mL", f"pH = {Lfix(pH, 2)}", expl, weight=3.5)
    return conclude(c, f"V_{{eq}} = {Lf(veq, 4)}\\ \\mathrm{{mL}},\\ pH = {Lfix(pH, 2)}")


@solver("dilution", CHIM, SUBJ_C, "Dilution et concentration", "3e–Lycée",
        [F("unknown", "Inconnue", "V₁ à prélever", "select", ["V₁ à prélever", "C₂ finale", "C₁ initiale"]), F("C1", "C₁ (mol/L)", "1.0", optional=True),
         F("V1", "V₁ (mL)", "", optional=True), F("C2", "C₂ (mol/L)", "0.05", optional=True), F("V2", "V₂ (mL)", "100", optional=True)],
        [{"unknown": "V₁ à prélever", "C1": "1.0", "V1": "", "C2": "0.05", "V2": "100"}], ["dilution", "concentration", "facteur de dilution"])
def dilution(p):
    c = new("Dilution", "C_1V_1 = C_2V_2")
    add(c, "Conservation de la quantité de matière", "n = C_1V_1 = C_2V_2", "La quantité de soluté ne change pas lors d'une dilution.", "C_1V_1=C_2V_2", weight=2)
    u = p["unknown"]
    if u.startswith("V₁"):
        C1, C2, V2 = _pos(p["C1"], "C₁"), _pos(p["C2"], "C₂"), _pos(p["V2"], "V₂")
        V1 = C2 * V2 / C1
        add(c, "Volume à prélever", f"V_1 = \\frac{{C_2V_2}}{{C_1}} = {Lf(V1, 4)}\\ \\mathrm{{mL}}", f"Facteur de dilution F = C₁/C₂ = {Lf(C1 / C2, 4)}.", weight=3)
        return conclude(c, f"V_1 = {Lf(V1, 4)}\\ \\mathrm{{mL}}")
    if u.startswith("C₂"):
        C1, V1, V2 = _pos(p["C1"], "C₁"), _pos(p["V1"], "V₁"), _pos(p["V2"], "V₂")
        C2 = C1 * V1 / V2
        add(c, "Concentration finale", f"C_2 = \\frac{{C_1V_1}}{{V_2}} = {Lf(C2, 4)}\\ \\mathrm{{mol/L}}", "", weight=3)
        return conclude(c, f"C_2 = {Lf(C2, 4)}\\ \\mathrm{{mol/L}}")
    C2, V1, V2 = _pos(p["C2"], "C₂"), _pos(p["V1"], "V₁"), _pos(p["V2"], "V₂")
    C1 = C2 * V2 / V1
    add(c, "Concentration initiale", f"C_1 = \\frac{{C_2V_2}}{{V_1}} = {Lf(C1, 4)}\\ \\mathrm{{mol/L}}", "", weight=3)
    return conclude(c, f"C_1 = {Lf(C1, 4)}\\ \\mathrm{{mol/L}}")


@solver("kinetics", CHIM, SUBJ_C, "Cinétique d'ordre 1 / désintégration radioactive", "Terminale–Université",
        [F("mode", "Donnée", "constante k (s⁻¹)", "select", ["constante k (s⁻¹)", "demi-vie t½ (s)"]), F("val", "Valeur", "0.0231"),
         F("A0", "Quantité initiale [A]₀ ou N₀", "1.0"), F("t", "Instant t (s)", "60")],
        [{"mode": "constante k (s⁻¹)", "val": "0.0231", "A0": "1.0", "t": "60"}], ["cinétique", "demi-vie", "radioactivité", "désintégration", "ordre 1"])
def kinetics(p):
    v, A0, t = _pos(p["val"], "valeur"), _pos(p["A0"], "A₀"), num(p["t"])
    c = new("Loi d'évolution d'ordre 1", "\\frac{dA}{dt} = -kA")
    add(c, "Équation différentielle", "\\frac{d[A]}{dt} = -k[A] \\Rightarrow [A](t) = [A]_0 e^{-kt}", "Solution de y' = −ky avec la condition initiale.", "[A]=[A]_0e^{-kt}", weight=2)
    k = v if p["mode"].startswith("constante") else sp.log(2) / v
    th = sp.log(2) / k
    add(c, "Constante et demi-vie", f"k = {Lf(k, 4)}\\ \\mathrm{{s^{{-1}}}} \\qquad t_{{1/2}} = \\frac{{\\ln 2}}{{k}} = {Lf(th, 4)}\\ \\mathrm{{s}}", "Durée au bout de laquelle la quantité est divisée par 2.", "t_{1/2}=\\frac{\\ln 2}{k}", weight=2.5)
    A = A0 * sp.exp(-k * t)
    add(c, f"Quantité à t = {Lf(t, 4)} s", f"[A](t) = {Lf(A, 4)} \\quad ({Lf(100 * A / A0, 3)}\\,\\%\\ \\text{{restant}})", "", weight=3)
    return conclude(c, f"[A](t) = {Lf(A, 4)}")


# ============================================================================
# OPTIQUE
# ============================================================================

@solver("refraction", OPT, SUBJ_P, "Réfraction : lois de Snell-Descartes", "2de–Terminale",
        [F("n1", "n₁ (milieu d'incidence)", "1.5"), F("n2", "n₂ (second milieu)", "1.0"), F("i1", "Angle d'incidence i₁ (°)", "30")],
        [{"n1": "1.5", "n2": "1.0", "i1": "30"}, {"n1": "1.5", "n2": "1.0", "i1": "60"}], ["réfraction", "snell", "descartes", "réflexion totale", "indice"])
def refraction(p):
    n1, n2, i1 = _pos(p["n1"], "n₁"), _pos(p["n2"], "n₂"), num(p["i1"])
    c = new("Réfraction", "n_1\\sin i_1 = n_2\\sin i_2")
    add(c, "Loi de Snell-Descartes", f"n_1\\sin i_1 = n_2\\sin i_2 \\Rightarrow \\sin i_2 = \\frac{{n_1}}{{n_2}}\\sin i_1 = {Lf(n1 / n2 * sp.sin(i1 * sp.pi / 180), 4)}", "", "n_1\\sin i_1=n_2\\sin i_2", weight=3)
    s = n1 / n2 * sp.sin(i1 * sp.pi / 180)
    if n1 > n2:
        ic = sp.asin(n2 / n1) * 180 / sp.pi
        add(c, "Angle limite", f"i_\\ell = \\arcsin\\frac{{n_2}}{{n_1}} = {Lf(ic, 4)}^\\circ", "Au-delà, plus de rayon réfracté : réflexion totale.", weight=2)
    if s > 1:
        return conclude(c, "\\sin i_2 > 1 \\Rightarrow \\text{réflexion totale}")
    i2 = sp.asin(s) * 180 / sp.pi
    return conclude(c, f"i_2 = {Lf(i2, 4)}^\\circ")


# ============================================================================
# ÉLECTRICITÉ
# ============================================================================

@solver("ohm_power", ELEC, SUBJ_P, "Loi d'Ohm, puissance et effet Joule", "4e–Lycée",
        [F("unknown", "Inconnue", "I (A)", "select", ["U (V)", "I (A)", "R (Ω)", "P (W)"]), F("U", "U (V)", "12", optional=True), F("I", "I (A)", "", optional=True),
         F("R", "R (Ω)", "40", optional=True), F("t", "Durée t (s) pour l'énergie (facultatif)", "3600", optional=True)],
        [{"unknown": "I (A)", "U": "12", "I": "", "R": "40", "t": "3600"}], ["ohm", "résistance", "tension", "intensité", "joule", "puissance"])
def ohm_power(p):
    u = p["unknown"].split()[0]
    vals = {k: (num(p[k]) if p.get(k, "").strip() else None) for k in ("U", "I", "R")}
    c = new("Loi d'Ohm", "U = RI")
    add(c, "Lois", "U = RI \\qquad P = UI = RI^2 = \\frac{U^2}{R}", "Convention récepteur.", "U=RI", weight=1)
    if u == "P":
        got = {k: v for k, v in vals.items() if v is not None}
        if len(got) < 2:
            raise InputError("Deux grandeurs parmi U, I, R sont nécessaires.")
        U_, I_, R_ = vals["U"], vals["I"], vals["R"]
        if U_ is None:
            U_ = R_ * I_
        if I_ is None:
            I_ = U_ / R_
        P_ = U_ * I_
        add(c, "Puissance", f"P = UI = {U(P_, 'W')}", "", weight=3)
        res = "P = " + U(P_, "W")
    else:
        if vals["U"] is None and u != "U":
            raise InputError("Renseignez U.")
        U_, I_, R_ = vals["U"], vals["I"], vals["R"]
        if u == "U":
            U_ = R_ * I_
            add(c, "Calcul de U", f"U = RI = {U(U_, 'V')}", "", weight=3)
            res = "U = " + U(U_, "V")
        elif u == "I":
            I_ = U_ / R_
            add(c, "Calcul de I", f"I = \\frac{{U}}{{R}} = {U(I_, 'A')}", "", weight=3)
            res = "I = " + U(I_, "A")
        else:
            R_ = U_ / I_
            add(c, "Calcul de R", f"R = \\frac{{U}}{{I}} = {U(R_, OHM)}", "", weight=3)
            res = "R = " + U(R_, OHM)
    if p.get("t", "").strip() and U_ is not None and I_ is not None:
        t = num(p["t"])
        E = U_ * I_ * t
        add(c, "Énergie dissipée", f"E = P\\,t = {U(E, 'J')} = {Lf(E / 3.6e6, 4)}\\ \\mathrm{{kWh}}", "Effet Joule.", "E=Pt", weight=1.5)
    return conclude(c, res)


@solver("rc_circuit", ELEC, SUBJ_P, "Dipôle RC : charge d'un condensateur", "Terminale–Université",
        [F("R", "R (Ω)", "1000"), F("C", "C (µF)", "100"), F("E", "E (V)", "5"), F("t", "Instant t (s)", "0.1")],
        [{"R": "1000", "C": "100", "E": "5", "t": "0.1"}], ["rc", "condensateur", "charge", "constante de temps"])
def rc_circuit(p):
    R, C_, E, t = _pos(p["R"], "R"), _pos(p["C"], "C") * sp.Integer(10) ** -6, num(p["E"]), num(p["t"])
    c = new("Charge d'un condensateur", "u_C(t) = E(1-e^{-t/\\tau})")
    tau = R * C_
    add(c, "Constante de temps", f"\\tau = RC = {U(tau, 's')}", "Elle caractérise la rapidité de la charge : à 5τ, la charge est quasi terminée (99,3 %).", "\\tau=RC", weight=2)
    add(c, "Équation différentielle", "\\tau\\frac{du_C}{dt} + u_C = E \\Rightarrow u_C(t) = E\\left(1-e^{-t/\\tau}\\right)", "Loi des mailles + relation du condensateur i = C du/dt.", weight=2.5)
    uc = E * (1 - sp.exp(-t / tau))
    add(c, f"Tension à t = {Lf(t)} s", f"u_C = {U(uc, 'V')}", "", weight=2.5)
    return conclude(c, f"\\tau = {U(tau, 's')},\\ u_C = {U(uc, 'V')}")


@solver("rlc", ELEC, SUBJ_P, "Circuit RLC série : résonance", "Terminale–CPGE",
        [F("R", "R (Ω)", "10"), F("L", "L (mH)", "50"), F("C", "C (µF)", "2")],
        [{"R": "10", "L": "50", "C": "2"}], ["rlc", "résonance", "facteur de qualité", "oscillateur"])
def rlc(p):
    R, L_, C_ = _pos(p["R"], "R"), _pos(p["L"], "L") * sp.Rational(1, 1000), _pos(p["C"], "C") * sp.Integer(10) ** -6
    c = new("Circuit RLC série", "")
    w0 = 1 / sp.sqrt(L_ * C_)
    add(c, "Pulsation et fréquence propres", f"\\omega_0 = \\frac{{1}}{{\\sqrt{{LC}}}} = {U(w0, RADS)},\\quad f_0 = \\frac{{\\omega_0}}{{2\\pi}} = {U(w0 / (2 * sp.pi), 'Hz')}", "", "f_0=\\frac1{2\\pi\\sqrt{LC}}", weight=3)
    Q = sp.sqrt(L_ / C_) / R
    add(c, "Facteur de qualité", f"Q = \\frac{{1}}{{R}}\\sqrt{{\\frac LC}} = {Lf(Q, 4)}", "Q grand : résonance aiguë.", weight=2.5)
    reg = "pseudo-périodique" if R < 2 * sp.sqrt(L_ / C_) else ("critique" if R == 2 * sp.sqrt(L_ / C_) else "apériodique")
    add(c, "Régime libre", f"R \\ {'<' if reg == 'pseudo-périodique' else '>'} \\ 2\\sqrt{{L/C}} = {Lf(2 * sp.sqrt(L_ / C_), 4)}\\ \\Omega \\Rightarrow \\text{{régime {reg}}}", "Comparaison de R à la résistance critique.", weight=2)
    return conclude(c, f"f_0 = {U(w0 / (2 * sp.pi), 'Hz')},\\ Q = {Lf(Q, 3)}")
