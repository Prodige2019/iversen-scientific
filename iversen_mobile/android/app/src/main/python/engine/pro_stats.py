"""Statistiques, dénombrement et probabilités."""
from __future__ import annotations

import math

import sympy as sp

from .pro_common import F, InputError, L, Lf, add, conclude, new, num, num_list, solver

CAT = "Statistiques et probabilités"


def _int(s, name):
    v = num(s)
    if not v.is_Integer or v < 0:
        raise InputError(f"« {name} » doit être un entier naturel.")
    return int(v)


def _quartile_fr(sorted_vals, q):
    """Convention française : Q1 = valeur de rang ⌈n/4⌉, Q3 = valeur de rang ⌈3n/4⌉."""
    n = len(sorted_vals)
    r = math.ceil(q * n)
    return sorted_vals[max(r, 1) - 1], r


@solver("descriptive", CAT, "Mathématiques", "Série statistique : moyenne, médiane, quartiles, écart-type", "3e–Terminale",
        [F("values", "Valeurs", "12 ; 15 ; 11 ; 15 ; 18 ; 9 ; 14", "textarea"),
         F("freq", "Effectifs (facultatif, même ordre)", "", optional=True)],
        [{"values": "12;15;11;15;18;9;14", "freq": ""}, {"values": "8;10;12;14", "freq": "3;5;4;2"}],
        ["moyenne", "médiane", "quartile", "écart-type", "variance", "statistique", "mode"])
def descriptive(p):
    vals = num_list(p["values"])
    freq = num_list(p["freq"]) if p.get("freq", "").strip() else [sp.Integer(1)] * len(vals)
    if len(freq) != len(vals):
        raise InputError("Il faut autant d'effectifs que de valeurs.")
    if any(f < 0 or not f.is_Integer for f in freq):
        raise InputError("Les effectifs doivent être des entiers positifs.")
    data = sorted([v for v, f in zip(vals, freq) for _ in range(int(f))], key=float)
    n = len(data)
    c = new("Série statistique", "\\text{Série de } n=" + str(n) + " \\text{ valeurs}")
    add(c, "Série ordonnée", ",\\ ".join(L(v) for v in data) if n <= 40 else "\\ldots", f"Effectif total n = {n}.", weight=0.5)
    mean = sp.nsimplify(sum(data) / n)
    add(c, "Moyenne", f"\\bar x = \\frac{{\\sum x_i}}{{n}} = \\frac{{{L(sum(data))}}}{{{n}}} = {L(mean)}" + ("" if mean.is_Integer else f" \\approx {Lf(mean, 4)}"),
        "Somme de toutes les valeurs divisée par l'effectif total.", "\\bar x=\\frac1n\\sum x_i", weight=2)
    if n % 2:
        med = data[n // 2]
        expl = f"n = {n} est impair : la médiane est la valeur de rang {(n + 1) // 2}."
    else:
        med = sp.nsimplify((data[n // 2 - 1] + data[n // 2]) / 2)
        expl = f"n = {n} est pair : la médiane est la moyenne des valeurs de rang {n // 2} et {n // 2 + 1}."
    add(c, "Médiane", f"\\text{{Me}} = {L(med)}", expl, weight=2)
    q1, r1 = _quartile_fr(data, sp.Rational(1, 4))
    q3, r3 = _quartile_fr(data, sp.Rational(3, 4))
    add(c, "Quartiles", f"Q_1 = {L(q1)}\\ (\\text{{rang }}{r1}) \\qquad Q_3 = {L(q3)}\\ (\\text{{rang }}{r3}) \\qquad Q_3-Q_1 = {L(q3 - q1)}",
        "Q₁ : plus petite valeur telle qu'au moins 25 % des données lui soient inférieures ou égales ; Q₃ de même pour 75 %.", weight=2)
    var = sp.nsimplify(sum((v - mean) ** 2 for v in data) / n)
    sd = sp.sqrt(var)
    add(c, "Variance et écart-type", f"V = \\frac{{1}}{{n}}\\sum (x_i-\\bar x)^2 = {L(var)} \\qquad \\sigma = \\sqrt{{V}} = {L(sd)} \\approx {Lf(sd, 4)}",
        "Variance : moyenne des carrés des écarts à la moyenne.", "V=\\frac1n\\sum x_i^2-\\bar x^2", weight=2.5)
    from collections import Counter
    cnt = Counter(data)
    mx = max(cnt.values())
    modes = sorted([k for k, v in cnt.items() if v == mx], key=float)
    mode_txt = ", ".join(L(m) for m in modes) if mx > 1 else "\\text{aucun}"
    add(c, "Mode et étendue", f"\\text{{Mode}} = {mode_txt} \\qquad e = {L(data[-1] - data[0])}",
        "Mode : valeur la plus fréquente. Étendue : max − min.", weight=0.5)
    return conclude(c, f"\\bar x = {L(mean)},\\ \\text{{Me}} = {L(med)},\\ \\sigma \\approx {Lf(sd, 3)}")


@solver("regression", CAT, "Mathématiques", "Régression linéaire (ajustement affine)", "1re–Terminale",
        [F("xs", "Valeurs de x", "1 ; 2 ; 3 ; 4 ; 5"), F("ys", "Valeurs de y", "2.1 ; 3.9 ; 6.2 ; 7.8 ; 10.1"),
         F("x0", "Prévision pour x = (facultatif)", "6", optional=True)],
        [{"xs": "1;2;3;4;5", "ys": "2.1;3.9;6.2;7.8;10.1", "x0": "6"}], ["régression", "ajustement", "corrélation", "droite de régression"])
def regression(p):
    X, Y = num_list(p["xs"]), num_list(p["ys"])
    if len(X) != len(Y) or len(X) < 2:
        raise InputError("Il faut le même nombre (≥ 2) de valeurs pour x et y.")
    n = len(X)
    mx, my = sp.nsimplify(sum(X) / n), sp.nsimplify(sum(Y) / n)
    sxx = sum((a - mx) ** 2 for a in X)
    syy = sum((b - my) ** 2 for b in Y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(X, Y))
    if sxx == 0:
        raise InputError("Toutes les valeurs de x sont égales : régression impossible.")
    c = new("Régression linéaire", "y = ax+b")
    add(c, "Moyennes", f"\\bar x = {L(mx)} \\qquad \\bar y = {L(my)}", "Point moyen G(x̄ ; ȳ) : la droite passe toujours par G.", weight=1.5)
    a_ = sp.nsimplify(sxy / sxx)
    b_ = sp.nsimplify(my - a_ * mx)
    add(c, "Coefficient directeur", f"a = \\frac{{\\sum (x_i-\\bar x)(y_i-\\bar y)}}{{\\sum (x_i-\\bar x)^2}} = \\frac{{{L(sxy)}}}{{{L(sxx)}}} \\approx {Lf(a_, 4)}",
        "Méthode des moindres carrés.", "a=\\frac{\\operatorname{cov}(x,y)}{V(x)}", weight=2.5)
    add(c, "Ordonnée à l'origine", f"b = \\bar y - a\\bar x \\approx {Lf(b_, 4)}", "Car la droite passe par G.", weight=1.5)
    r = sxy / sp.sqrt(sxx * syy) if syy != 0 else sp.Integer(1)
    add(c, "Coefficient de corrélation", f"r = \\frac{{\\operatorname{{cov}}(x,y)}}{{\\sigma_x\\sigma_y}} {'=' if r == 1 or r == -1 else chr(92) + 'approx'} {Lf(r, 4)}",
        "Plus |r| est proche de 1, meilleur est l'ajustement affine.", "-1\\le r\\le 1", weight=2)
    if p.get("x0", "").strip():
        x0 = num(p["x0"])
        add(c, f"Prévision en x = {L(x0)}", f"y \\approx {Lf(a_ * x0 + b_, 4)}", "On remplace x par la valeur donnée dans l'équation de la droite.", weight=1)
    sign = "=" if (a_.is_Integer and b_.is_Integer) else "\\approx"
    return conclude(c, f"y {sign} {Lf(a_, 4)}\\,x + {Lf(b_, 4)}".replace("+ -", "- "))


@solver("counting", CAT, "Mathématiques", "Dénombrement : factorielle, arrangements, combinaisons", "1re–Terminale",
        [F("n", "n", "10"), F("k", "k", "3")], [{"n": "10", "k": "3"}], ["combinaison", "arrangement", "factorielle", "dénombrement", "anagramme"])
def counting(p):
    n, k = _int(p["n"], "n"), _int(p["k"], "k")
    if k > n:
        raise InputError("Il faut k ≤ n.")
    c = new("Dénombrement", f"n={n},\\ k={k}")
    add(c, "Factorielle", f"{n}! = {math.factorial(n)}", "n! = n × (n−1) × … × 1.", "n!=n(n-1)\\cdots 1", weight=1)
    A = math.perm(n, k)
    add(c, "Arrangements (ordre important)", f"A_{{{n}}}^{{{k}}} = \\frac{{{n}!}}{{({n}-{k})!}} = {A}", "Listes ordonnées de k éléments distincts parmi n.", "A_n^k=\\frac{n!}{(n-k)!}", weight=2)
    C = math.comb(n, k)
    add(c, "Combinaisons (ordre sans importance)", f"\\binom{{{n}}}{{{k}}} = \\frac{{{n}!}}{{{k}!\\,({n}-{k})!}} = {C}", "Parties à k éléments d'un ensemble à n éléments.",
        "\\binom nk=\\frac{n!}{k!(n-k)!}", weight=2.5)
    add(c, "Puissance", f"{n}^{{{k}}} = {n ** k}", "Listes avec répétition possible (tirages avec remise).", weight=0.5)
    return conclude(c, f"A_{{{n}}}^{{{k}}} = {A},\\ \\binom{{{n}}}{{{k}}} = {C}")


@solver("bayes", CAT, "Mathématiques", "Probabilités conditionnelles et formule de Bayes", "1re–Terminale",
        [F("pA", "P(A)", "0.3"), F("pBA", "P(B | A)", "0.9"), F("pBnA", "P(B | non A)", "0.2")],
        [{"pA": "0.3", "pBA": "0.9", "pBnA": "0.2"}], ["conditionnelle", "bayes", "arbre", "probabilités totales"])
def bayes(p):
    pA, pBA, pBnA = num(p["pA"]), num(p["pBA"]), num(p["pBnA"])
    for v in (pA, pBA, pBnA):
        if not (0 <= v <= 1):
            raise InputError("Une probabilité doit être comprise entre 0 et 1.")
    c = new("Probabilités conditionnelles", "P(A),\\ P_A(B),\\ P_{\\bar A}(B)")
    add(c, "Arbre pondéré", f"P(A)={L(pA)},\\ P(\\bar A)={L(1 - pA)} \\quad P_A(B)={L(pBA)},\\ P_{{\\bar A}}(B)={L(pBnA)}",
        "Les probabilités des branches issues d'un même nœud ont pour somme 1.", weight=1)
    pB = pA * pBA + (1 - pA) * pBnA
    add(c, "Formule des probabilités totales", f"P(B) = P(A)P_A(B) + P(\\bar A)P_{{\\bar A}}(B) = {L(pA)}\\times{L(pBA)} + {L(1 - pA)}\\times{L(pBnA)} = {L(pB)}",
        "{A, Ā} forme une partition de l'univers.", "P(B)=P(A\\cap B)+P(\\bar A\\cap B)", weight=3)
    if pB == 0:
        return conclude(c, "P(B) = 0")
    pAB = sp.nsimplify(pA * pBA / pB)
    add(c, "Formule de Bayes", f"P_B(A) = \\frac{{P(A\\cap B)}}{{P(B)}} = \\frac{{{L(pA * pBA)}}}{{{L(pB)}}} = {L(pAB)} \\approx {Lf(pAB, 4)}",
        "Probabilité de A sachant que B est réalisé.", "P_B(A)=\\frac{P(A)P_A(B)}{P(B)}", weight=3)
    return conclude(c, f"P(B) = {L(pB)},\\quad P_B(A) \\approx {Lf(pAB, 4)}")


@solver("discrete_law", CAT, "Mathématiques", "Loi de probabilité discrète : espérance, variance", "1re–Terminale",
        [F("xs", "Valeurs x_i", "0 ; 1 ; 2 ; 3"), F("ps", "Probabilités p_i", "0.1 ; 0.4 ; 0.3 ; 0.2")],
        [{"xs": "0;1;2;3", "ps": "0.1;0.4;0.3;0.2"}], ["espérance", "variance", "loi de probabilité"])
def discrete_law(p):
    X, Pp = num_list(p["xs"]), num_list(p["ps"])
    if len(X) != len(Pp):
        raise InputError("Autant de probabilités que de valeurs.")
    tot = sum(Pp)
    c = new("Loi de probabilité discrète", "X")
    add(c, "Vérification", f"\\sum p_i = {L(tot)}" + (" = 1 \\checkmark" if tot == 1 else " \\neq 1"), "La somme des probabilités doit valoir 1.", weight=1.5)
    if tot != 1:
        raise InputError(f"La somme des probabilités vaut {tot}, elle doit valoir 1.")
    E = sp.nsimplify(sum(a * b for a, b in zip(X, Pp)))
    add(c, "Espérance", f"E(X) = \\sum x_i p_i = {L(E)}", "Moyenne pondérée par les probabilités.", "E(X)=\\sum x_ip_i", weight=2.5)
    V = sp.nsimplify(sum(a**2 * b for a, b in zip(X, Pp)) - E**2)
    add(c, "Variance et écart-type", f"V(X) = E(X^2) - E(X)^2 = {L(V)} \\qquad \\sigma = {L(sp.sqrt(V))} \\approx {Lf(sp.sqrt(V), 4)}",
        "Théorème de König-Huygens.", "V(X)=E(X^2)-E(X)^2", weight=2.5)
    return conclude(c, f"E(X)={L(E)},\\ V(X)={L(V)}")


@solver("normal_law", CAT, "Mathématiques", "Loi normale N(μ ; σ²)", "Terminale–Université",
        [F("mu", "Moyenne μ", "100"), F("sigma", "Écart-type σ", "15"), F("a", "Borne a", "85"), F("b", "Borne b", "130")],
        [{"mu": "100", "sigma": "15", "a": "85", "b": "130"}], ["loi normale", "gauss", "cloche"])
def normal_law(p):
    mu, sg = num(p["mu"]), num(p["sigma"])
    a, b = num(p["a"]), num(p["b"])
    if sg <= 0:
        raise InputError("σ doit être strictement positif.")
    if a > b:
        a, b = b, a
    c = new("Loi normale", "X \\sim \\mathcal N(\\mu,\\sigma^2)")
    za, zb = (a - mu) / sg, (b - mu) / sg
    add(c, "Centrage-réduction", f"Z = \\frac{{X-\\mu}}{{\\sigma}} \\sim \\mathcal N(0,1) \\qquad z_a = {L(za)},\\ z_b = {L(zb)}", "On se ramène à la loi normale centrée réduite.", weight=2)
    phi = lambda z: 0.5 * (1 + math.erf(float(z) / math.sqrt(2)))
    val = phi(zb) - phi(za)
    add(c, "Probabilité", f"P({L(a)} \\le X \\le {L(b)}) = \\Phi({Lf(zb, 3)}) - \\Phi({Lf(za, 3)}) \\approx {Lf(val, 4)}",
        "Φ est la fonction de répartition de N(0,1) (calculée numériquement).", weight=3)
    return conclude(c, f"P \\approx {Lf(val, 4)}")
