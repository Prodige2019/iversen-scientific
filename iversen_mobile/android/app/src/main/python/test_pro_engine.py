"""
Tests du catalogue « pro » (solveurs de la 6e à l'université).

Principe : chaque réponse est comparée à une valeur calculée INDÉPENDAMMENT (à la main,
ou par une identité mathématique), pas seulement « le solveur ne plante pas ».
Lancer :  python -m pytest test_pro_engine.py -q
"""
import json
import re
import sys
import warnings

import pytest
import sympy as sp

warnings.filterwarnings("ignore")

from engine.pro_common import REGISTRY, InputError, run_solver  # noqa: E402
from engine import router, online  # noqa: E402
from engine.router import classify, quick_solve  # noqa: E402
from engine.serialize import correction_to_dict, french_latex  # noqa: E402


def final(sid, **params):
    """LaTeX de l'étape « Réponse » (la dernière)."""
    c = run_solver(sid, params)
    assert c.steps[-1].title == "Réponse"
    return c.steps[-1].result_latex


def all_text(sid, **params):
    c = run_solver(sid, params)
    return " ".join((s.result_latex or "") + " " + (s.explanation or "") for s in c.steps)


# ------------------------------------------------------------------ catalogue
def test_catalog_is_complete_and_wellformed():
    cat = router.catalog()
    assert len(cat) >= 50
    ids = [s["id"] for s in cat]
    assert len(ids) == len(set(ids))
    for s in cat:
        assert s["fields"] and s["examples"], s["id"]
        names = {f["name"] for f in s["fields"]}
        for ex in s["examples"]:
            assert set(ex) <= names, (s["id"], ex)


def test_every_example_of_every_solver_runs():
    failures = []
    for sid, s in REGISTRY.items():
        for ex in s.examples:
            try:
                c = run_solver(sid, ex)
                assert c.steps and c.steps[-1].title in ("Réponse",) or sid == "primitive_integral"
                for st in c.steps:
                    assert st.result_latex is not None
            except Exception as e:  # noqa: BLE001
                failures.append((sid, ex, repr(e)[:120]))
    assert not failures, failures


def test_user_requested_topics_are_all_covered():
    """Chaque thème cité dans le cahier des charges doit avoir au moins un solveur."""
    wanted = {
        "limites": "limit", "dérivée": "derivative", "ensemble de définition": "domain", "point anguleux": "corner_points",
        "matrice": "matrix", "nombre complexe": "complex", "primitive": "primitive_integral", "intégrale": "primitive_integral",
        "équation différentielle": "ode", "équation": "equation", "inéquation": "inequality", "système": "system",
        "bicarrée": "equation", "pgcd-ppcm": "pgcd_ppcm", "numération": "base_conversion", "vecteurs": "vectors",
        "barycentre": "barycentre", "cercle": "circle", "triangle": "triangle", "angles orientés": "oriented_angle",
        "quadrilatère": "quadrilateral", "repérage": "lines", "fraction": "fractions", "statistiques": "descriptive",
        "probabilité": "bayes", "énergie": "energy", "force": "newton2", "moment d'une force": "moment_force",
        "cinématique": "projectile", "dynamique": "incline", "acide-base": "titration", "ph": "ph_weak",
        "adiabatique": "adiabatic", "torseur": "torseur", "optique": "refraction", "électricité": "ohm_power",
        "équilibrage chimique": "chemistry_balance", "étude de fonction": "function_study",
    }
    legacy = {"matrix", "complex", "chemistry_balance"}  # traités par les moteurs historiques (onglets dédiés)
    missing = [k for k, v in wanted.items() if v not in REGISTRY and v not in legacy]
    assert not missing, missing


# ------------------------------------------------------------------ arithmétique
def test_gcd_lcm():
    t = final("pgcd_ppcm", a="252", b="198")
    assert "18" in t and "2772" in t


def test_bezout_identity_holds():
    c = run_solver("bezout", {"a": "35", "b": "12"})
    m = re.search(r"u=(-?\d+),\\ v=(-?\d+)", c.steps[-1].result_latex)
    u, v = int(m.group(1)), int(m.group(2))
    assert 35 * u + 12 * v == 1


@pytest.mark.parametrize("val,fb,tb,expected", [("255", "10", "2", "11111111"), ("1011011", "2", "10", "91"), ("FF", "16", "8", "377")])
def test_base_conversion(val, fb, tb, expected):
    assert expected in final("base_conversion", value=val, from_base=fb, to_base=tb)


def test_factorisation():
    assert "2^{3} \\times 3^{2} \\times 5" in final("factorisation", n="360")


def test_fractions():
    assert "\\frac{5}{4}" in final("fractions", expr="3/4 + 5/6 - 1/3")


def test_euclidean_division():
    assert "q = 72" in final("div_euclid", a="1234", b="17") and "r = 10" in final("div_euclid", a="1234", b="17")


# ------------------------------------------------------------------ analyse
def test_limits():
    assert "= 2" in final("limit", f="(x**2-1)/(x-1)", a="1", side="les deux")
    assert "= 3" in final("limit", f="(3x**2+x)/(x**2-5)", a="+oo", side="les deux")
    assert "+\\infty" in final("limit", f="exp(x)/x", a="+oo", side="les deux") or "\\infty" in final("limit", f="exp(x)/x", a="+oo", side="les deux")
    assert "= 1" in final("limit", f="sin(x)/x", a="0", side="les deux")
    # 1/x en 0 : pas de limite, limites latérales opposées
    txt = all_text("limit", f="1/x", a="0", side="les deux")
    assert "pas de limite" in txt
    assert "= +\\infty" in final("limit", f="1/x", a="0", side="à droite (x→a⁺)")
    assert "= -\\infty" in final("limit", f="1/x", a="0", side="à gauche (x→a⁻)")


def test_derivative_matches_sympy_and_tangent():
    t = final("derivative", f="x**2*exp(x)", at="1")
    x = sp.Symbol("x")
    assert "x \\left(x + 2\\right) e^{x}" in t
    txt = all_text("derivative", f="x**2*exp(x)", at="1")
    # tangente en 1 : f(1)=e, f'(1)=3e -> y = 3e x - 2e
    assert "3 e x - 2 e" in txt


def test_domain_with_brackets():
    t = final("domain", f="sqrt(x-1)/(x**2-4)")
    assert "\\left[1 \\, ; \\, 2\\right[" in t and "\\left]2 \\, ; \\, +\\infty\\right[" in t
    t2 = final("domain", f="ln(x**2-3x+2)")
    assert "\\left]-\\infty \\, ; \\, 1\\right[" in t2 and "\\left]2 \\, ; \\, +\\infty\\right[" in t2


def test_corner_points_abs():
    txt = all_text("corner_points", f="Abs(x**2-4)", a="")
    assert "point anguleux" in txt and "demi-tangentes" in txt.lower() or "Demi-tangentes" in txt
    # |x| en 0 : dérivées -1 et 1
    t = all_text("corner_points", f="Abs(x)", a="0")
    assert "f'_g(0) = -1" in t and "f'_d(0) = 1" in t


def test_ode_second_order_with_initial_conditions():
    t = final("ode", eq="y'' + 4*y = 0", ic="y(0)=1, y'(0)=2")
    x = sp.Symbol("x")
    # solution attendue : cos(2x) + sin(2x)
    assert "\\cos{\\left(2 x \\right)}" in t and "\\sin{\\left(2 x \\right)}" in t
    t = final("ode", eq="y' = 2*y", ic="y(0)=3")
    assert "3 e^{2 x}" in t


def test_integral_values():
    assert "\\frac{\\pi}{4}" in final("primitive_integral", f="1/(x**2+1)", a="0", b="1")
    assert "= 1" in final("primitive_integral", f="ln(x)", a="1", b="e")
    assert "\\left(x - 1\\right) e^{x}" in final("primitive_integral", f="x*exp(x)", a="", b="")


def test_function_study_cubic():
    c = run_solver("function_study", {"f": "x**3-3*x+2"})
    txt = " ".join(s.result_latex for s in c.steps)
    assert "f(-1) = 4" in txt and "f(1) = 0" in txt          # max local 4 en -1, min local 0 en 1
    assert "\\nearrow" in txt and "\\searrow" in txt


def test_function_study_rational_has_vertical_asymptote_and_open_bounds():
    c = run_solver("function_study", {"f": "1/x"})
    txt = " ".join(s.result_latex for s in c.steps)
    assert "x = 0\\ \\text{(verticale)}" in txt
    assert "0^{-}" in txt and "0^{+}" in txt                # bornes ouvertes, pas ]-∞;0]


def test_function_study_with_abs_has_corner():
    txt = all_text("function_study", f="Abs(x-1)+x")
    assert "si" in txt and "x \\in \\left]-\\infty \\, ; \\, 1\\right[" in txt


# ------------------------------------------------------------------ algèbre
def _sols(latex):
    return latex


def test_bicarree_explains_substitution():
    c = run_solver("equation", {"eq": "x^4-5x^2+4=0", "domain": "ℝ"})
    titles = " ".join(s.title for s in c.steps)
    assert "bicarrée" in titles
    for v in ("-2", "-1", "1", "2"):
        assert v in c.steps[-1].result_latex


def test_trig_equation_gives_general_solutions_and_period_solutions():
    c = run_solver("equation", {"eq": "2cos(x)-1=0", "domain": "ℝ"})
    txt = " ".join(s.result_latex for s in c.steps)
    assert "2\\pi\\,k" in txt.replace(" ", "") or "2 \\pi\\,k" in txt
    assert "\\frac{\\pi}{3}" in c.steps[-1].result_latex and "\\frac{5 \\pi}{3}" in c.steps[-1].result_latex


def test_trig_quadratic_substitution():
    c = run_solver("equation", {"eq": "2cos(x)^2-cos(x)-1=0", "domain": "ℝ"})
    last = c.steps[-1].result_latex
    assert "0" in last and "\\frac{2 \\pi}{3}" in last and "\\frac{4 \\pi}{3}" in last


def test_absolute_value_equation():
    t = final("equation", eq="|2x-1|=5", domain="ℝ")
    assert "-2" in t and "3" in t


def test_irrational_equation_rejects_extraneous_root():
    c = run_solver("equation", {"eq": "sqrt(2x+1)=x-1", "domain": "ℝ"})
    assert c.steps[-1].result_latex.count(";") == 0 and "4" in c.steps[-1].result_latex
    assert any("rejet" in s.title.lower() for s in c.steps)  # la racine x=0 est rejetée


def test_rational_equation_excludes_forbidden_value():
    c = run_solver("equation", {"eq": "(x^2-4)/(x-2)=0", "domain": "ℝ"})
    assert "-2" in c.steps[-1].result_latex and "\\left\\{ 2" not in c.steps[-1].result_latex
    assert any("interdite" in s.title.lower() for s in c.steps)


def test_exponential_equation():
    t = final("equation", eq="exp(2x)-3exp(x)+2=0", domain="ℝ")
    assert "0" in t and "\\ln{\\left(2 \\right)}" in t


def test_log_equation_respects_domain():
    t = final("equation", eq="ln(x)+ln(x-1)=ln(6)", domain="ℝ")
    assert "3" in t and "-2" not in t


def test_cubic_with_rational_roots():
    t = final("equation", eq="x^3-6x^2+11x-6=0", domain="ℝ")
    for v in ("1", "2", "3"):
        assert v in t


def test_complex_domain():
    t = final("equation", eq="x^2+x+1=0", domain="ℂ")
    assert "i" in t


@pytest.mark.parametrize("ineq,expected", [
    ("x^2-3x+2<0", "\\left]1 \\, ; \\, 2\\right["),
    ("(x-1)/(x+2)>=0", "\\left]-\\infty \\, ; \\, -2\\right[ \\cup \\left[1 \\, ; \\, +\\infty\\right["),
    ("|x-2|<=3", "\\left[-1 \\, ; \\, 5\\right]"),
    ("x^3-x>0", "\\left]-1 \\, ; \\, 0\\right[ \\cup \\left]1 \\, ; \\, +\\infty\\right["),
])
def test_inequalities_use_french_brackets(ineq, expected):
    assert expected in final("inequality", ineq=ineq)


def test_inequality_has_sign_table():
    c = run_solver("inequality", {"ineq": "(x-1)/(x+2)>=0"})
    tbl = [s for s in c.steps if "signes" in s.title]
    assert tbl and "\\begin{array}" in tbl[0].result_latex and "\\|" in tbl[0].result_latex


def test_irrational_inequality():
    t = final("inequality", ineq="sqrt(x+1)<x-1")
    assert "\\left]" in t and "+\\infty" in t


def test_inequality_system_intersection():
    t = final("ineq_system", ineqs="2x-1>3\nx^2<25")
    assert "\\left]2 \\, ; \\, 5\\right[" in t


def test_linear_systems_unique_infinite_none():
    assert "\\left( 1 ; 2 ; 3 \\right)" in final("system", eqs="x+y+z=6\nx-y+z=2\n2x+y-z=1")
    assert "\\varnothing" in final("system", eqs="x+y=1\nx+y=2")
    assert "\\mathbb{R}" in final("system", eqs="x+2y=3\n2x+4y=6")


def test_nonlinear_system():
    t = final("system", eqs="x^2+y^2=25\nx+y=7")
    assert "3 ; 4" in t and "4 ; 3" in t


# ------------------------------------------------------------------ géométrie
def test_vectors():
    t = all_text("vectors", u="(3;4)", v="(-4;3)")
    assert "orthogonaux" in t and "\\|\\vec u\\| = 5" in t
    assert "colinéaires" in final("vectors", u="(2;4)", v="(1;2)")


def test_barycentre_values():
    # G = (2*(1,2) + 1*(4,-1) + 3*(0,5)) / 6 = (1, 3)
    assert "G\\left(1 \\, ; \\, 3\\right)" in final("barycentre", pts="1;2;2\n4;-1;1\n0;5;3")


def test_triangle_area_and_nature():
    t = final("triangle", A="(0;0)", B="(4;0)", C="(1;3)")
    assert "\\mathcal A = 6" in t
    t = final("triangle", A="(0;0)", B="(2;0)", C="(1;sqrt(3))")
    assert "équilatéral" in t
    t = final("triangle", A="(0;0)", B="(3;0)", C="(0;4)")
    assert "rectangle" in t


def test_circle_three_points():
    t = final("circle", mode="trois points", d1="(0;0)", d2="(4;0)", d3="(0;2)", line="")
    assert "\\left(x-2\\right)^2 + \\left(y-1\\right)^2 = 5" in t


def test_circle_from_general_equation_signs():
    t = final("circle", mode="équation développée", d1="x^2+y^2-4x+6y-12=0", d2="", d3="", line="")
    assert "\\left(y+3\\right)^2" in t and "= 25" in t    # (y+3), pas (y--3)


def test_circle_line_tangent():
    txt = all_text("circle", mode="centre et rayon", d1="(0;0)", d2="1", d3="", line="y = 1")
    assert "tangente" in txt.lower()


def test_quadrilateral_nature():
    assert "carré" in final("quadrilateral", A="(0;0)", B="(2;0)", C="(2;2)", D="(0;2)")
    assert "parallélogramme" in final("quadrilateral", A="(0;0)", B="(4;1)", C="(5;4)", D="(1;3)")


def test_oriented_angles():
    assert "- \\frac{\\pi}{6}" in final("oriented_angle", mode="mesure en radians", v1="47π/6", v2="")
    assert "-30" in final("oriented_angle", mode="mesure en degrés", v1="-1110", v2="")


def test_lines():
    assert "y = 3 x - 1" in final("lines", mode="équation par deux points", a="(1;2)", b="(3;8)", c="")
    assert "\\frac{1}{5}" in final("lines", mode="distance point–droite", a="(2;3)", b="3x-4y+5=0", c="")


# ------------------------------------------------------------------ statistiques
def test_descriptive_stats():
    t = all_text("descriptive", values="12;15;11;15;18;9;14", freq="")
    assert "\\frac{94}{7}" in t                      # moyenne
    assert "\\text{Me} = 14" in t
    t = all_text("descriptive", values="8;10;12;14", freq="3;5;4;2")
    assert "\\frac{75}{7}" in t


def test_regression_exact_line():
    t = final("regression", xs="1;2;3;4;5", ys="3;5;7;9;11", x0="")
    assert "y = 2\\,x + 1" in t                    # ajustement parfait : égalité exacte, pas ≈
    assert "\\sigma_y} = 1" in all_text("regression", xs="1;2;3;4;5", ys="3;5;7;9;11", x0="")


def test_combinatorics():
    assert "\\binom{10}{3} = 120" in final("counting", n="10", k="3")


def test_bayes():
    # P(B)=0.3*0.9+0.7*0.2=0.41 ; P(A|B)=0.27/0.41=0.6585
    t = final("bayes", pA="0.3", pBA="0.9", pBnA="0.2")
    assert "\\frac{41}{100}" in t and "0{,}6585" in t


def test_normal_law_symmetric_interval():
    t = final("normal_law", mu="0", sigma="1", a="-1.96", b="1.96")
    assert "0{,}95" in t


# ------------------------------------------------------------------ physique
def test_incline():
    # a = g(sin30 - 0.2 cos30)=3.2057 ; v = sqrt(2*a*4)=5.0638
    t = final("incline", m="5", alpha="30", mu="0.2", d="4", g="9.81")
    assert "3{,}206" in t and "5{,}064" in t


def test_projectile_range_and_height():
    t = final("projectile", v0="20", angle="45", h0="0", g="9.81")
    assert "40{,}77" in t and "10{,}19" in t


def test_newton_second_law():
    # R = (10-4, 6) = (6,6) ; |R| = 8.485 ; a = 4.243
    assert "4{,}243" in final("newton2", forces="10;0\n6;90\n4;180", m="2")


def test_energy_conservation_with_friction():
    # Ec_f = 2*9.81*10 - 20 = 176.2 J ; v = sqrt(176.2) = 13.274
    assert "13{,}27" in final("energy", m="2", vi="0", hi="10", hf="0", W="-20", g="9.81")


def test_moment_equilibrium():
    assert "25" in final("moment_force", mode="équilibre (théorème des moments)", F1="40", d1="0.5", angle="90", d2="0.8")


def test_torseur_change_of_point_and_invariant():
    t = all_text("torseur", R="(2;0;1)", A="(0;0;0)", MA="(1;3;-2)", B="(1;2;0)")
    assert "\\begin{pmatrix} -1 \\\\ 4 \\\\ 2 \\end{pmatrix}" in t     # M_B = M_A + BA ∧ R
    assert "glisseur" in t                                              # R·M = 0


def test_ideal_gas_molar_volume():
    assert "0{,}02241" in final("ideal_gas", unknown="V (m³)", P="101325", V="", n="1", T="273.15")


def test_adiabatic_laplace():
    t = final("adiabatic", P1="100000", V1="0.002", V2="0.001", gamma="1.4", T1="300")
    assert "263\\,902" in t and "159{,}8" in t and "395{,}9" in t


def test_circular_motion():
    # r=0.5, T=2 -> w=pi, v=pi/2=1.5708, a=pi^2/2=4.9348
    t = final("circular", r="0.5", mode="période T (s)", val="2")
    assert "1{,}571" in t and "4{,}935" in t


def test_refraction_and_total_reflection():
    assert "48{,}59" in final("refraction", n1="1.5", n2="1.0", i1="30")
    assert "réflexion totale" in final("refraction", n1="1.5", n2="1.0", i1="60")


def test_ohm_and_rc_and_rlc():
    assert "0{,}3" in final("ohm_power", unknown="I (A)", U="12", I="", R="40", t="")
    assert "0{,}1" in final("rc_circuit", R="1000", C="100", E="5", t="0.1")          # tau = 0.1 s
    assert "503{,}3" in final("rlc", R="10", L="50", C="2")


def test_gravitation_iss_like_orbit():
    t = final("gravitation", M="5.97e24", r="6.771e6")
    assert "7671" in t


# ------------------------------------------------------------------ chimie
def test_ph_strong_and_weak():
    assert "pH = 2{,}00" in final("ph_strong", kind="acide fort", c="0.01")
    assert "pH = 11{,}00" in final("ph_strong", kind="base forte", c="0.001")
    assert "pH = 2{,}88" in final("ph_weak", kind="acide faible", pKa="4.75", c="0.1")
    assert "pH = 10{,}97" in final("ph_weak", kind="base faible", pKa="9.25", c="0.05")


def test_buffer_and_half_equivalence():
    assert "pH = 5{,}05" in final("buffer", pKa="4.75", base="0.2", acid="0.1")
    # à la demi-équivalence : pH = pKa
    t = final("titration", acid="acide faible", pKa="4.75", Ca="0.10", Va="20", Cb="0.10", Vb="10")
    assert "pH = 4{,}75" in t and "V_{eq} = 20" in t
    t = final("titration", acid="acide fort", pKa="", Ca="0.10", Va="20", Cb="0.10", Vb="20")
    assert "pH = 7{,}00" in t


def test_dilution_and_kinetics():
    assert "V_1 = 5\\ " in final("dilution", unknown="V₁ à prélever", C1="1.0", V1="", C2="0.05", V2="100")   # C2V2/C1 = 5 mL
    t = final("kinetics", mode="demi-vie t½ (s)", val="30", A0="1.0", t="60")
    assert "0{,}25" in t


# ------------------------------------------------------------------ erreurs de saisie
@pytest.mark.parametrize("sid,params", [
    ("pgcd_ppcm", {"a": "abc", "b": "3"}), ("limit", {"f": "((", "a": "1", "side": "les deux"}),
    ("triangle", {"A": "(0;0)", "B": "(1;1)", "C": "(2;2)"}), ("equation", {"eq": "x^2", "domain": "ℝ"}),
    ("ph_strong", {"kind": "acide fort", "c": "-1"}), ("barycentre", {"pts": "1;2;1\n3;4;-1"}),
])
def test_bad_inputs_raise_clear_french_errors(sid, params):
    with pytest.raises(InputError) as e:
        run_solver(sid, params)
    assert str(e.value).strip()


def test_missing_required_field():
    with pytest.raises(InputError):
        run_solver("pgcd_ppcm", {"a": "", "b": "5"})


# ------------------------------------------------------------------ routeur
@pytest.mark.parametrize("text,sid", [
    ("pgcd(252,198)", "pgcd_ppcm"), ("ppcm de 12 et 18", "pgcd_ppcm"), ("factorise 360", "factorisation"),
    ("limite de (x^2-1)/(x-1) en 1", "limit"), ("lim x->+oo (3x^2+x)/(x^2-5)", "limit"),
    ("dérivée de x^2*exp(x)", "derivative"), ("primitive de x*e^x", "primitive_integral"),
    ("intégrale de sin(x) de 0 à pi", "primitive_integral"), ("domaine de sqrt(x-1)/(x-2)", "domain"),
    ("résoudre x^2-5x+6=0", "equation"), ("x^2-3x+2 < 0", "inequality"), ("x+y=5 ; x-y=1", "system"),
    ("2x-1>3 ; x^2<25", "ineq_system"), ("convertir 255 en base 2", "base_conversion"), ("y' = 2y", "ode"),
    ("f(x)=x^3-3x", "function_study"), ("étudier la fonction ln(x)/x", "function_study"), ("12 15 11 15 18", "descriptive"),
])
def test_quick_router(text, sid):
    assert classify(text)[0] == sid
    quick_solve(text)  # et la résolution aboutit


def test_router_flags_chemistry_and_unknown():
    with pytest.raises(InputError, match="CHIMIE"):
        classify("Fe + O2 -> Fe2O3")
    with pytest.raises(InputError):
        classify("blabla")


def test_normalisation_french_notation():
    from engine.pro_common import P
    x = sp.Symbol("x", real=True)
    assert sp.simplify(P("x²−5x+6") - (x**2 - 5 * x + 6)) == 0
    assert sp.simplify(P("√(x+1)") - sp.sqrt(x + 1)) == 0
    assert sp.simplify(P("|x-2|") - sp.Abs(x - 2)) == 0
    assert P("e^x") == sp.exp(x)
    assert P("2,5") == sp.Rational(5, 2)


# ------------------------------------------------------------------ présentation
def test_french_latex_postprocessing():
    out = french_latex("\\begin{cases} 1 & \\text{for}\\: x = 1 \\\\ 0 & \\text{otherwise} \\end{cases}")
    assert "otherwise" not in out and "for" not in out and "sinon" in out
    assert french_latex("\\lim_{x \\to +\\infty} f(x) = \\infty") .endswith("= +\\infty")
    assert "\\ln{" in french_latex("\\log{x}")


def test_no_english_leaks_in_any_example_output():
    bad = []
    for sid, s in REGISTRY.items():
        for ex in s.examples:
            d = correction_to_dict(run_solver(sid, ex))
            blob = json.dumps(d, ensure_ascii=False)
            for w in ("otherwise", "\\tilde", r"\bnan\b", r"\bzoo\b", r"oo\)"):
                if re.search(w, blob):
                    bad.append((sid, w))
    assert not bad, bad


def test_set_answers_always_use_outward_brackets():
    """Jamais ( ; ) pour un intervalle ouvert : toujours ] ; [ (notation française)."""
    for sid in ("inequality", "ineq_system", "domain"):
        for ex in REGISTRY[sid].examples:
            ans = run_solver(sid, ex).steps[-1].result_latex
            assert not re.search(r"\\left\(.*?;.*?\\right\)", ans), (sid, ans)


# ------------------------------------------------------------------ API
@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient
    import app as A
    return TestClient(A.app)


def test_api_catalog_and_solve(client):
    r = client.get("/api/catalog")
    assert r.status_code == 200 and len(r.json()) >= 50
    r = client.post("/api/solve", json={"solver_id": "pgcd_ppcm", "params": {"a": "84", "b": "126"}})
    assert r.status_code == 200 and r.json()["solver_id"] == "pgcd_ppcm" and "42" in r.json()["steps"][-1]["result_latex"]


def test_api_solve_errors_are_400_not_500(client):
    r = client.post("/api/solve", json={"solver_id": "pgcd_ppcm", "params": {"a": "x", "b": "3"}})
    assert r.status_code == 400 and r.json()["detail"]
    r = client.post("/api/solve", json={"solver_id": "nope", "params": {}})
    assert r.status_code == 400


def test_api_quick_including_chemistry(client):
    r = client.post("/api/quick", json={"text": "résoudre x^2-5x+6=0"})
    assert r.status_code == 200 and "2" in r.json()["steps"][-1]["result_latex"]
    r = client.post("/api/quick", json={"text": "Fe + O2 -> Fe2O3"})
    assert r.status_code == 200 and r.json()["solver_id"] == "chemistry_balance"
    r = client.post("/api/quick", json={"text": "blabla"})
    assert r.status_code == 400


def test_api_ocr_text_classifies_lines(client):
    r = client.post("/api/ocr-text", json={"lines": ["Exercice 3", "Résoudre x²-5x+6=0", "f(x)=x^3-3x"]})
    assert r.status_code == 200
    c = r.json()["candidates"]
    assert c[0]["detected"] is None
    assert c[1]["detected"]["solver_id"] == "equation"
    assert c[2]["detected"]["solver_id"] == "function_study"


def test_api_legacy_endpoints_now_use_pro_engine(client):
    r = client.post("/api/solve-equation", json={"equation_str": "x^4-5x^2+4=0"})
    assert r.status_code == 200 and any("bicarrée" in s["title"] for s in r.json()["steps"])
    r = client.post("/api/correct", json={"function_str": "x**3-3*x+2"})
    assert r.status_code == 200 and any("tableau de variations" in s["title"] for s in r.json()["steps"])
    assert r.json()["function_str"] == "x**3-3*x+2"


# ------------------------------------------------------------------ mode en ligne
def test_online_requires_key(client, monkeypatch, tmp_path):
    import settings_store
    monkeypatch.setattr(settings_store, "_cached", tmp_path)
    monkeypatch.delenv("IVERSEN_ONLINE_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = client.post("/api/online-solve", json={"problem": "Un train part à 8h..."})
    assert r.status_code == 400 and "non configuré" in r.json()["detail"]


def test_online_key_lifecycle_never_leaks_key(client, monkeypatch, tmp_path):
    import settings_store
    monkeypatch.setattr(settings_store, "_cached", tmp_path)
    monkeypatch.delenv("IVERSEN_ONLINE_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert client.get("/api/online-status").json() == {"configured": False}
    assert client.post("/api/online-key", json={"key": "sk-test-1234567890"}).json() == {"configured": True}
    assert "sk-test" not in client.get("/api/online-status").text
    assert "sk-test" not in client.get("/api/health").text
    assert client.delete("/api/online-key").json() == {"configured": False}


def test_online_answer_is_flagged_unverified(monkeypatch, tmp_path):
    import settings_store
    monkeypatch.setattr(settings_store, "_cached", tmp_path)
    monkeypatch.setenv("IVERSEN_ONLINE_KEY", "k" * 20)

    def fake(payload, key):
        assert key == "k" * 20 and payload["model"] and "Exercice" in payload["messages"][0]["content"]
        body = {"title": "Train", "steps": [{"title": "Mise en équation", "latex": "d = vt", "explanation": "..."}], "final_latex": "t = 2\\ \\mathrm{h}"}
        return {"content": [{"type": "text", "text": "```json\n" + json.dumps(body) + "\n```"}]}

    c = online.ask_online("Un train roule à 90 km/h pendant 2 h. Distance ?", transport=fake)
    d = correction_to_dict(c)
    assert d["score"] is None                                   # aucune note : rien n'a été vérifié
    assert "non vérifiée" in d["steps"][-1]["warning"]
    assert d["steps"][-1]["result_latex"].startswith("\\boxed{")


def test_online_handles_garbage_reply_without_crashing(monkeypatch, tmp_path):
    import settings_store
    monkeypatch.setattr(settings_store, "_cached", tmp_path)
    monkeypatch.setenv("IVERSEN_ONLINE_KEY", "k" * 20)
    c = online.ask_online("énoncé", transport=lambda p, k: {"content": [{"type": "text", "text": "pas du json"}]})
    assert c.steps and c.steps[-1].warning


def test_online_network_failure_is_a_clear_message(monkeypatch, tmp_path):
    import settings_store
    import urllib.error
    monkeypatch.setattr(settings_store, "_cached", tmp_path)
    monkeypatch.setenv("IVERSEN_ONLINE_KEY", "k" * 20)

    def boom(req, timeout=0):
        raise urllib.error.URLError("no network")
    monkeypatch.setattr(online.urllib.request, "urlopen", boom)
    with pytest.raises(InputError, match="Pas de connexion"):
        online.ask_online("énoncé")


# ------------------------------------------------------------------ compatibilité Android (Python 3.11)
def test_new_modules_have_no_py311_incompatible_fstrings():
    """L'APK embarque Python 3.11 : pas de guillemet identique imbriqué ni d'antislash dans {}
    d'une f-string (accepté par 3.12 seulement). On l'attrape ici, sous 3.12 aussi."""
    import tokenize, io, pathlib
    root = pathlib.Path(__file__).parent
    offenders = []
    files = list((root / "engine").glob("pro_*.py")) + [root / "engine" / "router.py", root / "engine" / "online.py",
                                                         root / "settings_store.py", root / "export_engine" / "latex_render.py"]
    for f in files:
        src = f.read_text(encoding="utf8")
        if sys.version_info >= (3, 12):
            for tok in tokenize.generate_tokens(io.StringIO(src).readline):
                if tok.type == tokenize.FSTRING_MIDDLE:
                    continue
            # analyse structurelle des champs {…} d'f-strings
            import ast
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, ast.JoinedStr):
                    seg = ast.get_source_segment(src, node) or ""
                    quote = seg.lstrip("fFrR")[:1]
                    for v in node.values:
                        if isinstance(v, ast.FormattedValue):
                            inner = ast.get_source_segment(src, v.value) or ""
                            if "\\" in inner or (quote and quote in inner and not seg.lstrip("fFrR").startswith(quote * 3)):
                                offenders.append((f.name, node.lineno))
    assert not offenders, offenders


# ------------------------------------------------------------------ robustesse (aucun blocage, aucune erreur 500)
def _default_params(s):
    return {f.name: f.default for f in s.fields}


def test_every_solver_runs_with_its_form_default_values():
    """Ce que l'utilisateur obtient en cliquant « Résoudre » sans rien changer."""
    failures = []
    for sid, s in REGISTRY.items():
        try:
            run_solver(sid, _default_params(s))
        except Exception as e:  # noqa: BLE001
            failures.append((sid, repr(e)[:100]))
    assert not failures, failures


def test_hostile_inputs_only_ever_raise_clear_input_errors():
    """Chaque champ de chaque solveur reçoit des entrées absurdes : seul InputError est admis
    (sinon l'utilisateur verrait une erreur 500), et vite (pas de blocage)."""
    import signal
    junk = ["", "abc", "((", "1/0", "1e999", "9**9**9", "x" * 300, "sqrt(-1)"]

    class _TO(Exception):
        pass

    def _h(*_):
        raise _TO()

    use_alarm = hasattr(signal, "SIGALRM")
    if use_alarm:
        signal.signal(signal.SIGALRM, _h)
    bad = []
    for sid, s in REGISTRY.items():
        base = dict(s.examples[0])
        for f in s.fields:
            for j in junk:
                p = dict(base)
                p[f.name] = j
                if use_alarm:
                    signal.alarm(4)
                try:
                    run_solver(sid, p)
                except InputError:
                    pass
                except _TO:
                    bad.append((sid, f.name, j[:12], "bloqué > 4 s"))
                except Exception as e:  # noqa: BLE001
                    bad.append((sid, f.name, j[:12], type(e).__name__))
                finally:
                    if use_alarm:
                        signal.alarm(0)
    assert not bad, bad[:10]


@pytest.mark.parametrize("txt", ["9**9**9", "9^9^9", "x**100000", "100000!", "2**(10**9)"])
def test_giant_computations_are_refused_up_front(txt):
    from engine.pro_common import GuardError, P
    with pytest.raises(GuardError):
        P(txt)


def test_guard_covers_legacy_engines_through_the_api(client):
    for ep, body in [("/api/correct", {"function_str": "x**9**9**9"}), ("/api/solve-equation", {"equation_str": "x^100000=1"}),
                     ("/api/analyze-integral", {"function_str": "2**(10**9)*x"})]:
        r = client.post(ep, json=body)
        assert r.status_code == 400, (ep, r.status_code)
        assert "démesur" in r.json()["detail"]


def test_numeric_fields_reject_letters_infinity_and_huge_values():
    from engine.pro_common import num
    for bad in ("abc", "1/0", "oo", "1e999", "10**50"):
        with pytest.raises(InputError):
            num(bad)
    assert num("2,5") == sp.Rational(5, 2) and num("1e-5") == sp.Rational(1, 100000) and num("5.97e24") == 597 * 10**22


def test_factorisation_size_limit():
    with pytest.raises(InputError, match="trop grand"):
        run_solver("factorisation", {"n": "123456789012345678901"})
    assert "2^{3} \\times 3^{2} \\times 5" in final("factorisation", n="360")


def test_runaway_computation_is_really_stopped_in_thread_mode():
    """Mode Android (pas de processus à tuer) : un calcul SymPy qui ne finit pas doit être interrompu,
    pas continuer à chauffer le téléphone."""
    import concurrent.futures, threading, time
    import app as A

    def runaway():
        x = sp.Symbol("x")
        while True:
            sp.expand((x + 1) ** 150)

    before = threading.active_count()
    t0 = time.time()
    with pytest.raises(concurrent.futures.TimeoutError):
        A._run_in_killable_thread(runaway, (), {}, 1.0)
    assert time.time() - t0 < 6
    time.sleep(0.3)
    assert threading.active_count() <= before            # le thread a réellement disparu
    assert A._run_in_killable_thread(lambda a: a + 1, (41,), {}, 5) == 42
    with pytest.raises(ZeroDivisionError):
        A._run_in_killable_thread(lambda: 1 / 0, (), {}, 5)


# ------------------------------------------------------------------ graphiques
FIGURE_SOLVERS = ["circle", "triangle", "quadrilateral", "lines", "vectors", "barycentre", "oriented_angle", "projectile",
                  "regression", "rc_circuit", "kinetics", "normal_law", "discrete_law"]


@pytest.mark.parametrize("sid", FIGURE_SOLVERS)
def test_figure_is_produced_and_numerically_clean(sid):
    import math
    c = run_solver(sid, REGISTRY[sid].examples[0])
    fig = getattr(c, "figure", None)
    assert fig and fig["title"] and fig["traces"], sid
    for t in fig["traces"]:
        assert t["x"] and len(t["x"]) == len(t["y"])
        assert all(math.isfinite(v) for v in t["x"] + t["y"]), (sid, t["name"])
    json.dumps(fig)                                    # sérialisable tel quel pour l'API


def test_figure_geometry_is_correct():
    # cercle de centre (1;2) et rayon 3 : tous les points du tracé sont à distance 3 du centre
    c = run_solver("circle", {"mode": "centre et rayon", "d1": "(1;2)", "d2": "3", "d3": "", "line": ""})
    ring = [t for t in c.figure["traces"] if t["name"] == "Cercle"][0]
    import math
    assert all(abs(math.hypot(a - 1, b - 2) - 3) < 1e-3 for a, b in zip(ring["x"], ring["y"]))
    # trajectoire 45° / 20 m/s : le point d'impact est la portée v²sin2α/g = 40,77 m, à y = 0
    c = run_solver("projectile", {"v0": "20", "angle": "45", "h0": "0", "g": "9.81"})
    imp = [t for t in c.figure["traces"] if t["name"] == "Impact"][0]
    assert abs(imp["x"][0] - 40.77) < 0.02 and abs(imp["y"][0]) < 1e-6
    # angle orienté : 47π/6 ≡ -π/6 -> M = (cos, sin) = (0,866 ; -0,5)
    c = run_solver("oriented_angle", {"mode": "mesure en radians", "v1": "47π/6", "v2": ""})
    m = [t for t in c.figure["traces"] if t["name"] == "M"][0]
    assert abs(m["x"][0] - 0.866) < 1e-3 and abs(m["y"][0] + 0.5) < 1e-3


def test_figure_failure_never_breaks_the_correction(monkeypatch):
    from engine import pro_figures
    monkeypatch.setitem(pro_figures.FIGURES, "circle", lambda p: 1 / 0)
    c = run_solver("circle", REGISTRY["circle"].examples[0])
    assert c.steps and getattr(c, "figure", None) is None


def test_api_returns_figure(client):
    r = client.post("/api/solve", json={"solver_id": "projectile", "params": {"v0": "20", "angle": "45", "h0": "0", "g": "9.81"}})
    assert r.status_code == 200 and r.json()["figure"]["traces"]
    r = client.post("/api/solve", json={"solver_id": "pgcd_ppcm", "params": {"a": "12", "b": "18"}})
    assert r.json()["figure"] is None


# ------------------------------------------------------------------ fonctions mêlées / composées
def test_square_and_curly_brackets_are_parentheses():
    from engine.pro_common import P
    x = sp.Symbol("x", real=True)
    assert P("exp[ln(4x-1)]", evaluate=False).has(sp.log)
    assert sp.simplify(P("e^{-x}") - sp.exp(-x)) == 0
    assert sp.simplify(P("[x+1]*[x-1]") - (x**2 - 1)) == 0
    assert sp.simplify(P("\\frac{x+1}{x-1}") - (x + 1) / (x - 1)) == 0
    assert sp.simplify(P("\\sqrt{x}\\cdot\\ln(x)") - sp.sqrt(x) * sp.log(x)) == 0


USER_EXPR = "(exp[log(4x-1)])/1-exp(x)"


def test_user_reported_expression_all_entry_points(client):
    """Cas rapporté : fonctions mêlées avec crochets ; le domaine doit rester ]1/4 ; +∞[ (ln(4x−1) existe)."""
    r = client.post("/api/correct", json={"function_str": USER_EXPR})
    assert r.status_code == 200
    steps = {s["title"]: s["result_latex"] for s in r.json()["steps"]}
    assert "\\left]\\frac{1}{4} \\, ; \\, +\\infty\\right[" in steps["Ensemble de définition"]
    assert "Simplification de l'expression" in steps
    assert "8 \\ln{\\left(2 \\right)}" in steps["Extremums locaux"]           # f(ln 4) = 8 ln 2 − 5
    r = client.post("/api/quick", json={"text": "Calculer la dérivée de f(x)=" + USER_EXPR})
    assert r.status_code == 200 and "4 - e^{x}" in r.json()["steps"][-1]["result_latex"]
    r = client.post("/api/quick", json={"text": "Déterminer l'ensemble de définition de f(x)=" + USER_EXPR})
    assert r.status_code == 200 and "\\frac{1}{4}" in r.json()["steps"][-1]["result_latex"]
    r = client.post("/api/plot-data", json={"function_str": USER_EXPR})
    xs = [a for a, b in zip(r.json()["x"], r.json()["y"]) if b is not None]
    assert r.status_code == 200 and xs and min(xs) >= 0.25 - 1e-9              # rien n'est tracé là où f n'existe pas


def _oracle_points():
    import numpy as np
    return [round(v, 4) + 0.00037 for v in np.linspace(-6, 6, 161)]


@pytest.mark.parametrize("txt", __import__("mixed_functions").MIXED)
def test_mixed_function_domain_and_derivative_match_independent_oracle(txt):
    """Domaine ET dérivée comparés à un évaluateur réel écrit à part (ln d'un négatif = non défini, etc.)."""
    from engine.pro_common import P
    from engine.pro_calculus import domain_full
    from mixed_functions import real_eval
    x = sp.Symbol("x", real=True)
    f, fu = P(txt), P(txt, evaluate=False)
    D, _ = domain_full(txt, f)
    pts = _oracle_points()
    wrong = [v for v in pts if (real_eval(fu, v) is not None) != bool(D.contains(sp.Float(v)))]
    assert not wrong, (txt, str(D), wrong[:3])
    df = sp.lambdify(x, sp.diff(f, x), "math")
    for v in pts:
        a, b, c0 = real_eval(fu, v - 1e-6), real_eval(fu, v + 1e-6), real_eval(fu, v)
        if None in (a, b, c0) or max(abs(a), abs(b)) > 1e100:
            continue
        num = (b - a) / 2e-6
        if abs(num) < 1e8:
            assert abs(float(df(v)) - num) <= 1e-3 * (1 + abs(num)), (txt, v)


def test_mixed_functions_full_study_never_crashes_or_hangs():
    import signal
    from mixed_functions import MIXED

    class _TO(Exception):
        pass

    def _h(*_):
        raise _TO()

    ok_oscillating = {"cos(exp(x))"}          # f' s'annule une infinité de fois : refus explicite et honnête
    signal.signal(signal.SIGALRM, _h)
    problems = []
    for txt in MIXED:
        signal.alarm(25)
        try:
            run_solver("function_study", {"f": txt})
        except InputError as e:
            if txt not in ok_oscillating:
                problems.append((txt, str(e)[:60]))
        except _TO:
            problems.append((txt, "bloqué > 25 s"))
        finally:
            signal.alarm(0)
    assert not problems, problems


def test_transcendental_critical_points_are_found_numerically():
    c = run_solver("function_study", {"f": "ln(x)/exp(x)"})
    txt = " ".join(s.result_latex for s in c.steps)
    assert "1{,}763" in txt and "0{,}09726" in txt                    # max de ln(x)·e^(−x) : x≈1,763 ; f≈0,0973
    c = run_solver("function_study", {"f": "x^x"})
    txt = " ".join(s.result_latex for s in c.steps)
    assert "0{,}3679" in txt and "0{,}6922" in txt                    # min de x^x en 1/e : e^(−1/e)


def test_abs_of_log_study():
    txt = " ".join(s.result_latex for s in run_solver("function_study", {"f": "abs(ln(x))"}).steps)
    assert "x \\in \\left]0 \\, ; \\, 1\\right[" in txt and "point anguleux" in txt


# ------------------------------------------------------------------ énoncés rédigés « comme dans un cahier »
from exercise_bank import BANK  # noqa: E402


@pytest.mark.parametrize("statement,expected_solver,fragment", BANK, ids=[b[0][:50] for b in BANK])
def test_exercise_bank_right_solver_and_right_answer(statement, expected_solver, fragment):
    sid, corr = quick_solve(statement)
    assert sid == expected_solver
    blob = " ".join((s.result_latex or "") + " " + s.title for s in corr.steps)
    assert fragment in blob


@pytest.mark.parametrize("prose", [
    "Un train part de Paris à 8h à 90 km/h, un autre de Lyon à 9h à 120 km/h. Quand se croisent-ils ?",
    "Expliquer pourquoi le ciel est bleu", "blabla (((", "Bonjour, voici mon devoir",
])
def test_prose_is_reported_not_guessed(prose):
    from engine.pro_common import NotRecognized
    with pytest.raises(NotRecognized):
        quick_solve(prose)


def test_simple_physics_prose_is_solved_locally():
    """Un problème « une formule » rédigé est résolu hors ligne (t = d / v = 5 h) ; les problèmes à plusieurs phases restent refusés."""
    _, c = quick_solve("Un train part de Paris à 8h à 90 km/h. Combien de temps pour parcourir 450 km ?")
    assert "5\\ \\mathrm{h}" in c.steps[-1].result_latex


def test_integral_exponents_are_not_corrupted():
    """Régression : ∫₀¹ 1/(1+x²) donnait ln3/2 (x² lu comme x2). Doit valoir π/4."""
    _, c = quick_solve("Calculer l'intégrale I = ∫_0^1 1/(1+x²) dx")
    assert "\\frac{\\pi}{4}" in c.steps[-1].result_latex
    _, c = quick_solve("Calculer l'intégrale de 0 à 1 de x²")
    assert "\\frac{1}{3}" in c.steps[-1].result_latex


def test_unknown_words_are_rejected_not_read_as_letter_products():
    from engine.pro_common import P
    for bad in ("1/x à droite", "droite", "x pour tout réel"):
        with pytest.raises(InputError):
            P(bad)
    assert P("xy+2") is not None and P("2xyz") is not None


# ------------------------------------------------------------------ séries d'exercices : segmentation, documents, lot
SHEET = """Exercice 1 : Résoudre dans ℝ les équations suivantes :
a) x²−5x+6=0
b) 2x+3=11
c) |2x−1|=5
Exercice 2
1) Calculer la dérivée de f(x)=x²e^x
2) Déterminer l'ensemble de définition de f(x)=√(x−1)/(x−2)
3) Calculer la limite de (x²−1)/(x−1) quand x tend vers 1
Exercice 3 : Un train part de Paris à 8h à 90 km/h. Combien de temps pour 450 km ?
a) Calculer le PGCD de 252 et 198
b) Résoudre le système :
x+y=5 ; x−y=1
Page 2/3"""


def test_segmentation_splits_exercises_and_inherits_instruction():
    from engine.segment import segment_text
    seg = segment_text(SHEET)
    titles = [e["title"] for e in seg["exercises"]]
    assert titles == ["Exercice 1", "Exercice 2", "Exercice 3"]
    ex1 = seg["exercises"][0]["items"]
    assert [i["text"] for i in ex1] == ["x²−5x+6=0", "2x+3=11", "|2x−1|=5"]
    assert all(i["context"].startswith("Résoudre dans ℝ les équations") for i in ex1)        # consigne héritée
    assert all(i["detected"]["solver_id"] == "equation" for i in ex1)
    ex3 = seg["exercises"][2]["items"]
    assert ex3[-1]["detected"]["solver_id"] == "system"                                      # ligne coupée recollée
    assert "x+y=5" in ex3[-1]["statement"] and "Page" not in seg["exercises"][2]["items"][-1]["statement"]
    train = [i for e in seg["exercises"] for i in e["items"] if "train" in i["text"]]
    assert len(train) == 1                      # ce problème simple est désormais résolu localement (loi v = d/t)
    assert seg["stats"]["items"] == 9 and seg["stats"]["recognized"] == 9


def test_own_instruction_overrides_inherited_context():
    from engine.segment import compose
    assert compose("Résoudre dans ℝ", "x²−4=0") == "Résoudre dans ℝ : x²−4=0"
    assert compose("Résoudre dans ℝ", "Calculer la dérivée de x²") == "Calculer la dérivée de x²"


def _docx_bytes(build):
    import io
    from docx import Document
    d = Document()
    build(d)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def test_docx_reads_text_tables_word_equations_and_superscripts():
    from lxml import etree
    from engine.documents import extract_document
    M = "http://schemas.openxmlformats.org/officeDocument/2006/math"

    def build(d):
        d.add_paragraph("Exercice 1")
        p = d.add_paragraph("a) Résoudre x")
        r = p.add_run("2")
        r.font.superscript = True                       # x² saisi avec la mise en forme « exposant » de Word
        p.add_run("-5x+6=0")
        p2 = d.add_paragraph("b) Calculer la dérivée de ")
        p2._p.append(etree.fromstring(                  # équation de l'éditeur d'équations Word : f(x)=x²/(x+1)
            f'<m:oMath xmlns:m="{M}"><m:r><m:t>f(x)=</m:t></m:r><m:f><m:num><m:sSup><m:e><m:r><m:t>x</m:t></m:r></m:e>'
            f'<m:sup><m:r><m:t>2</m:t></m:r></m:sup></m:sSup></m:num><m:den><m:r><m:t>x+1</m:t></m:r></m:den></m:f></m:oMath>'))
        t = d.add_table(rows=1, cols=2)
        t.cell(0, 0).text, t.cell(0, 1).text = "c) pgcd(84,126)", "d) Factoriser x²−4"

    r = extract_document("serie.docx", _docx_bytes(build))
    text = "\n".join(r["lines"])
    assert "x^2-5x+6=0" in text                                          # exposant Word -> ^2
    assert "f(x)=(x^(2))/(x+1)" in text                                   # équation Word lue
    assert "pgcd(84,126)" in text and "Factoriser x²−4" in text           # tableau lu
    from engine.segment import segment_lines
    seg = segment_lines(r["lines"])
    sids = [i["detected"]["solver_id"] for e in seg["exercises"] for i in e["items"]]
    assert sids == ["equation", "derivative", "pgcd_ppcm", "expression_ops"]


def test_pdf_with_text_and_scanned_pdf():
    import io
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from engine.documents import extract_document
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 780
    for line in ["Exercice 1", "a) Resoudre 2x+3=11", "b) Calculer le PGCD de 252 et 198", "c) Factoriser x^2-4"]:
        c.drawString(60, y, line)
        y -= 24
    c.showPage()
    c.save()
    r = extract_document("feuille.pdf", buf.getvalue())
    assert r["kind"] == "pdf" and not r["needs_ocr"] and any("PGCD" in l for l in r["lines"])
    from engine.segment import segment_lines
    seg = segment_lines(r["lines"])
    assert [i["detected"]["solver_id"] for e in seg["exercises"] for i in e["items"]] == ["equation", "pgcd_ppcm", "expression_ops"]
    # PDF scanné : aucune couche texte -> signalé, jamais d'exercices inventés
    from PIL import Image
    buf2 = io.BytesIO()
    img = Image.new("RGB", (600, 300), "white")
    c2 = canvas.Canvas(buf2, pagesize=A4)
    from reportlab.lib.utils import ImageReader
    c2.drawImage(ImageReader(img), 50, 400, 400, 200)
    c2.showPage()
    c2.save()
    r2 = extract_document("scan.pdf", buf2.getvalue())
    assert r2["needs_ocr"] or not any(l.strip() for l in r2["lines"])


def test_unsupported_and_corrupt_documents_give_clear_errors():
    from engine.documents import extract_document
    for name, data in (("a.doc", b"x"), ("a.xyz", b"x"), ("a.docx", b"not a zip"), ("a.pdf", b"%PDF-broken"), ("a.txt", b"")):
        with pytest.raises(InputError):
            extract_document(name, data)
    assert extract_document("a.txt", "x²−4=0\n2x=6".encode("utf-8"))["lines"] == ["x²−4=0", "2x=6"]


def test_ocr_fixes_dangerous_silent_misreadings():
    from engine.ocr_fix import fix_ocr_line, suspicious_exponent
    assert fix_ocr_line("x*2-5x+6=0") == "x^2-5x+6=0"            # sinon : x·2−5x+6=0 -> réponse FAUSSE sans erreur
    assert fix_ocr_line("In(x)=1") == "ln(x)=1"
    assert fix_ocr_line("2*x+3=11") == "2*x+3=11"                 # une vraie multiplication n'est jamais touchée
    assert fix_ocr_line("3*2") == "3*2"
    assert suspicious_exponent("x2-5x+6=0") and not suspicious_exponent("2x+3=11") and not suspicious_exponent("x^2-4")
    from engine.segment import segment_lines
    seg = segment_lines(["Résoudre dans R : x*2-5x+6=0"], ocr=True)
    it = seg["exercises"][0]["items"][0]
    assert "x^2" in it["statement"] and it["detected"]["solver_id"] == "equation"
    seg = segment_lines(["x2-5x+6=0"])
    assert seg["exercises"][0]["items"][0]["check_exponent"] is True


def test_batch_isolates_failures_and_reports_each_status(client):
    items = [
        {"id": "a", "text": "x²−5x+6=0", "context": "Résoudre dans ℝ"},
        {"id": "b", "text": "Un train part de Paris à 8h. Combien de temps ?"},
        {"id": "c", "text": "Calculer la dérivée de f(x)=9**9**9"},
        {"id": "d", "text": "Calculer le PGCD de 84 et 126"},
        {"id": "e", "text": "Calculer 1/0"},
    ]
    r = client.post("/api/solve-batch", json={"items": items})
    assert r.status_code == 200
    res = {x["id"]: x for x in r.json()["results"]}
    assert res["a"]["status"] == "ok" and "2 \\; ; \\; 3" in res["a"]["correction"]["steps"][-1]["result_latex"]
    assert res["b"]["status"] == "unrecognized"
    assert res["c"]["status"] == "error" and "démesur" in res["c"]["message"]
    assert res["d"]["status"] == "ok" and "42" in res["d"]["correction"]["steps"][-1]["result_latex"]
    assert res["e"]["status"] == "error"                                      # un échec n'interrompt pas les autres
    assert r.json()["summary"] == {"ok": 2, "unrecognized": 1, "error": 2, "timeout": 0}


def test_batch_limits_and_validation(client):
    assert client.post("/api/solve-batch", json={"items": []}).status_code == 400
    assert client.post("/api/solve-batch", json={"items": [{"id": "x"}]}).status_code == 400
    many = [{"id": str(i), "text": "2x=4", "context": "Résoudre"} for i in range(26)]
    assert client.post("/api/solve-batch", json={"items": many}).status_code == 400


def test_import_document_endpoint_end_to_end(client):
    r = client.post("/api/import-document", files={"file": ("serie.txt", SHEET.encode("utf-8"), "text/plain")})
    assert r.status_code == 200
    d = r.json()
    assert d["extraction"]["kind"] == "text" and d["segmentation"]["stats"]["items"] == 9
    r = client.post("/api/import-document", files={"file": ("x.doc", b"abc", "application/msword")})
    assert r.status_code == 400 and ".docx" in r.json()["detail"]
    r = client.post("/api/segment", json={"lines": ["a) 2x+3=11"], "ocr": True})
    assert r.status_code == 200 and r.json()["stats"]["items"] == 1
    assert client.post("/api/segment", json={"text": ""}).status_code == 400


def test_series_end_to_end_matches_expected_answers(client):
    seg = client.post("/api/segment", json={"text": SHEET}).json()
    items = [{"id": i["id"], "text": i["text"], "context": i["context"]} for e in seg["exercises"] for i in e["items"]]
    out = []
    for k in range(0, len(items), 4):
        out += client.post("/api/solve-batch", json={"items": items[k:k + 4]}).json()["results"]
    st = {r["id"]: r["status"] for r in out}
    assert list(st.values()).count("ok") == 9 and list(st.values()).count("unrecognized") == 0


# ---------------------------------------------------------------- clé gratuite : Gemini / Groq
def _fake_urlopen(captured, reply):
    import io, json as _json

    class R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake(req, timeout=0):
        captured["url"] = req.full_url
        captured["headers"] = {k.lower(): v for k, v in req.header_items()}
        captured["body"] = _json.loads(req.data.decode())
        return R(_json.dumps(reply).encode())
    return fake


def test_provider_is_detected_from_the_key():
    from engine.online import detect_provider
    assert detect_provider("AIzaSyEXAMPLE") == "gemini"
    assert detect_provider("gsk_abc") == "groq"
    assert detect_provider("sk-ant-api03-x") == "anthropic"
    assert detect_provider("AIzaSy", "groq") == "groq"


def test_gemini_free_key_request_and_reply(monkeypatch, tmp_path):
    import settings_store
    monkeypatch.setattr(settings_store, "_cached", tmp_path)
    for v in ("IVERSEN_ONLINE_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "GROQ_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(v, raising=False)
    settings_store.set_online_key("AIzaSyFAKEKEY1234567890")
    cap = {}
    reply = {"candidates": [{"content": {"parts": [{"text": '{"title":"T","steps":[{"title":"a","latex":"x","explanation":"e"}],"final_latex":"x=2"}'}]}}]}
    monkeypatch.setattr(online.urllib.request, "urlopen", _fake_urlopen(cap, reply))
    c = online.ask_online("Résoudre 2x=4")
    assert "generativelanguage.googleapis.com" in cap["url"] and "gemini" in cap["url"]
    assert cap["headers"]["x-goog-api-key"] == "AIzaSyFAKEKEY1234567890"
    assert cap["body"]["systemInstruction"]["parts"][0]["text"] and cap["body"]["contents"][0]["parts"][-1]["text"].startswith("Exercice")
    assert c.steps[-1].warning and "x=2" in c.steps[-1].result_latex


def test_gemini_photo_is_sent_as_inline_data(monkeypatch, tmp_path):
    import base64, settings_store
    monkeypatch.setattr(settings_store, "_cached", tmp_path)
    for v in ("IVERSEN_ONLINE_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "GROQ_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(v, raising=False)
    settings_store.set_online_key("AIzaSyFAKEKEY1234567890")
    cap = {}
    monkeypatch.setattr(online.urllib.request, "urlopen", _fake_urlopen(cap, {"candidates": [{"content": {"parts": [{"text": "1) Résoudre x^2=4"}]}}]}))
    txt = online.transcribe_image(base64.b64encode(b"\x89PNG....").decode(), "image/png")
    assert txt.startswith("1)")
    assert any("inlineData" in p for p in cap["body"]["contents"][0]["parts"])


def test_gemini_falls_back_to_next_model_on_404(monkeypatch, tmp_path):
    import io, json as _json, settings_store, urllib.error
    monkeypatch.setattr(settings_store, "_cached", tmp_path)
    for v in ("IVERSEN_ONLINE_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "GROQ_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(v, raising=False)
    settings_store.set_online_key("AIzaSyFAKEKEY1234567890")
    calls = []

    class R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake(req, timeout=0):
        calls.append(req.full_url)
        if len(calls) == 1:
            raise urllib.error.HTTPError(req.full_url, 404, "nf", {}, None)
        return R(_json.dumps({"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}).encode())
    monkeypatch.setattr(online.urllib.request, "urlopen", fake)
    online.transcribe_image("QUJD", "image/png")
    assert len(calls) == 2 and calls[0] != calls[1]


def test_groq_key_uses_openai_format(monkeypatch, tmp_path):
    import settings_store
    monkeypatch.setattr(settings_store, "_cached", tmp_path)
    for v in ("IVERSEN_ONLINE_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "GROQ_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(v, raising=False)
    settings_store.set_online_key("gsk_FAKEFAKEFAKE")
    cap = {}
    monkeypatch.setattr(online.urllib.request, "urlopen", _fake_urlopen(cap, {"choices": [{"message": {"content": "1) a"}}]}))
    online.transcribe_image("QUJD", "image/png")
    assert "api.groq.com" in cap["url"] and cap["headers"]["authorization"] == "Bearer gsk_FAKEFAKEFAKE"
    assert cap["body"]["messages"][1]["content"][1]["type"] == "image_url"


def test_online_config_endpoint(client, monkeypatch, tmp_path):
    import settings_store
    monkeypatch.setattr(settings_store, "_cached", tmp_path)
    r = client.post("/api/online-config", json={"provider": "groq", "model": "x/y"})
    assert r.status_code == 200 and r.json()["provider"] == "groq"
    assert client.post("/api/online-config", json={"provider": "nope"}).status_code == 400
    assert client.post("/api/online-config", json={"provider": "openai", "base_url": "http://insecure"}).status_code == 400


def test_unrecognized_statement_is_formalized_then_solved_locally(client, monkeypatch):
    import json as _json
    import settings_store
    from engine import online
    monkeypatch.setattr(settings_store, "get_online_key", lambda: "AIzaFAKE")
    reply = _json.dumps({"problems": [{"label": "temps", "command": "Résoudre 90*t=450"}]})
    monkeypatch.setattr(online, "default_transport", lambda payload, key, timeout=60: {"content": [{"type": "text", "text": reply}]})
    out = client.post("/api/solve-batch", json={"items": [{"id": "a", "text": "Un vélo roule, combien de temps met-il pour une sortie mystère ?"}]}).json()
    r = out["results"][0]
    assert r["status"] == "ok" and r["solver_id"] == "assisted"
    assert "5" in r["correction"]["steps"][-1]["result_latex"]


def test_ai_import_transcribes_then_segments(client, monkeypatch):
    import settings_store
    from engine import online
    monkeypatch.setattr(settings_store, "get_online_key", lambda: "AIzaFAKE")
    monkeypatch.setattr(online, "transcribe_image", lambda b64, t="image/png", transport=None: "Exercice 1\n1) x^2-5x+6=0\n2) 2x+3=11")
    r = client.post("/api/import-document-ai", files={"file": ("a.jpg", b"\xff\xd8fake", "image/jpeg")})
    assert r.status_code == 200 and r.json()["segmentation"]["stats"]["recognized"] == 2


def test_gemini_models_are_discovered_from_the_account(monkeypatch, tmp_path):
    import io, json as _json, settings_store
    monkeypatch.setattr(settings_store, "_cached", tmp_path)
    for v in ("IVERSEN_ONLINE_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "GROQ_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(v, raising=False)
    online._gemini_cache.clear()
    gm = ["generateContent"]
    listing = {"models": [
        {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": gm},
        {"name": "models/gemini-3.8-flash", "supportedGenerationMethods": gm},
        {"name": "models/gemini-3.5-flash-lite", "supportedGenerationMethods": gm},
        {"name": "models/gemini-3.8-flash-image", "supportedGenerationMethods": gm},
        {"name": "models/text-embedding-9", "supportedGenerationMethods": ["embedContent"]}]}

    class R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.setattr(online.urllib.request, "urlopen", lambda req, timeout=0: R(_json.dumps(listing).encode()))
    c = online._gemini_candidates("AIzaSyKEYKEYKEYKEYKEY")
    assert c[:2] == ["gemini-flash-latest", "gemini-flash-lite-latest"]
    assert c.index("gemini-3.8-flash") < c.index("gemini-2.5-flash") and "gemini-3.8-flash-image" not in c


def test_cross_check_marks_diverging_lines(client, monkeypatch):
    import io, settings_store
    from PIL import Image, ImageDraw, ImageFont
    from engine import online
    f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 34)
    im = Image.new("RGB", (1000, 260), "white")
    d = ImageDraw.Draw(im)
    for i, t in enumerate(["Exercice 1", "1) Résoudre 2x + 3 = 11", "2) Résoudre x + 1 = 4"]):
        d.text((40, 20 + i * 70), t, font=f, fill="black")
    b = io.BytesIO(); im.save(b, "PNG")
    monkeypatch.setattr(settings_store, "get_online_key", lambda: "AIzaFAKE")
    monkeypatch.setattr(online, "transcribe_image", lambda b64, t="image/png", transport=None: "Exercice 1\n1) Résoudre 2x + 3 = 11\n2) Résoudre x^2 + 1 = 4")
    r = client.post("/api/import-document?verify=true", files={"file": ("a.png", b.getvalue(), "image/png")}).json()
    items = {i["text"].replace(" ", ""): i for e in r["segmentation"]["exercises"] for i in e["items"]}
    assert items["Résoudre2x+3=11"]["uncertain"] is False
    assert items["Résoudrex+1=4"]["uncertain"] is True


def test_unsolved_item_falls_back_to_assistant_answer(client, monkeypatch):
    import settings_store, app as appmod
    from engine import online
    from engine.models import Correction, Step
    appmod._ASSIST_STATE.clear()
    monkeypatch.setattr(settings_store, "get_online_key", lambda: "AIzaFAKE")
    monkeypatch.setattr(online, "formalize", lambda *a, **k: (_ for _ in ()).throw(online.InputError("traduction impossible")))
    monkeypatch.setattr(online, "ask_online", lambda problem, **k: Correction("IA", "", [Step(title="Réponse", result_latex="42", explanation="42")]))
    r = client.post("/api/solve-batch", json={"items": [{"id": "a", "text": "Un casse-tête sans formule reconnaissable ?"}]}).json()["results"][0]
    assert r["status"] == "ok" and r["solver_id"] == "assistant_ai" and "non vérifiée" in r["label"].lower()


def test_assistant_down_is_reported_once_and_fast(client, monkeypatch):
    import settings_store, app as appmod
    from engine import online
    appmod._ASSIST_STATE.clear()
    calls = []
    monkeypatch.setattr(settings_store, "get_online_key", lambda: "AIzaFAKE")

    def boom(*a, **k):
        calls.append(1)
        raise online.InputError("Quota gratuit atteint : réessayez plus tard.")
    monkeypatch.setattr(online, "formalize", boom)
    out = client.post("/api/solve-batch", json={"items": [{"id": str(i), "text": f"Un casse-tête inconnu numéro {i} ?"} for i in range(3)]}).json()["results"]
    assert all(r["status"] == "unrecognized" and "Quota gratuit" in r["message"] for r in out)
    assert len(calls) <= 4          # pas un appel par exercice (2 traductions parallèles au premier échec)
    appmod._ASSIST_STATE.clear()


def test_shared_function_definition_is_applied_to_following_questions(client):
    text = "Exercice 1\nSoit f(x)=x^2-3x.\n1) Calculer f(2)\n2) Dériver f(x)\n"
    seg = client.post("/api/segment", json={"text": text}).json()
    items = seg["exercises"][0]["items"]
    assert [i["text"] for i in items] == ["Calculer f(2)", "Dériver f(x)"]      # la définition n'est plus une « question »
    res = client.post("/api/solve-batch", json={"items": [{"id": i["id"], "text": i["text"], "context": i.get("context", "")} for i in items]}).json()["results"]
    assert [r["status"] for r in res] == ["ok", "ok"]
    assert "-2" in res[0]["correction"]["steps"][-1]["result_latex"].replace(" ", "")
    assert "2 x - 3" in res[1]["correction"]["steps"][-1]["result_latex"] or "2x-3" in res[1]["correction"]["steps"][-1]["result_latex"].replace(" ", "")


def test_undefined_function_is_refused_not_guessed():
    import pytest
    from engine.router import quick_solve
    from engine.pro_common import NotRecognized
    with pytest.raises(NotRecognized):
        quick_solve("Dériver f(x)")
