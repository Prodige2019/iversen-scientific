"""Arithmétique : PGCD/PPCM, Bézout, décomposition, numération, fractions, congruences."""
from __future__ import annotations

import math
from typing import Dict, List

import sympy as sp

from .pro_common import (F, InputError, L, add, conclude, new, num, solver)

CAT = "Arithmétique et numération"


def _int(s, name="n") -> int:
    v = num(s)
    if not v.is_Integer:
        raise InputError(f"« {name} » doit être un entier (reçu : {s}).")
    return int(v)


def _euclid_rows(a: int, b: int) -> List[tuple]:
    rows = []
    while b:
        q, r = divmod(a, b)
        rows.append((a, b, q, r))
        a, b = b, r
    return rows


def _fact_latex(n: int) -> str:
    f = sp.factorint(n)
    if n == 1:
        return "1"
    return " \\times ".join(f"{p}^{{{e}}}" if e > 1 else f"{p}" for p, e in sorted(f.items()))


@solver("pgcd_ppcm", CAT, "Mathématiques", "PGCD et PPCM", "6e–Terminale",
        [F("a", "Premier nombre", "252"), F("b", "Second nombre", "198")],
        [{"a": "252", "b": "198"}, {"a": "84", "b": "126"}], ["pgcd", "ppcm", "euclide"])
def pgcd_ppcm(p: Dict[str, str]):
    a, b = _int(p["a"], "a"), _int(p["b"], "b")
    if a <= 0 or b <= 0:
        raise InputError("Le PGCD/PPCM se calcule ici sur des entiers strictement positifs.")
    c = new(f"PGCD et PPCM de {a} et {b}", f"\\operatorname{{PGCD}}({a},{b})")
    big, small = max(a, b), min(a, b)
    rows = _euclid_rows(big, small)
    lines = " \\\\ ".join(f"{A} &= {B} \\times {q} + {r}" for A, B, q, r in rows)
    add(c, "Algorithme d'Euclide", f"\\begin{{aligned}} {lines} \\end{{aligned}}",
        "On divise successivement : le dernier reste non nul est le PGCD.",
        "\\operatorname{PGCD}(a,b)=\\operatorname{PGCD}(b,r)\\ \\text{où } r \\text{ est le reste de } a \\div b", weight=2)
    g = math.gcd(a, b)
    add(c, "PGCD", f"\\operatorname{{PGCD}}({a},{b}) = {g}",
        f"Dernier reste non nul : {g}.", weight=1.5)
    add(c, "Décomposition en facteurs premiers",
        f"{a} = {_fact_latex(a)} \\qquad {b} = {_fact_latex(b)}",
        "Vérification par les facteurs premiers : le PGCD prend les facteurs communs avec le plus petit exposant, le PPCM tous les facteurs avec le plus grand exposant.")
    l = a * b // g
    add(c, "PPCM", f"\\operatorname{{PPCM}}({a},{b}) = \\frac{{{a} \\times {b}}}{{{g}}} = {l}",
        "On utilise la relation PGCD × PPCM = a × b.",
        "\\operatorname{PGCD}(a,b)\\times\\operatorname{PPCM}(a,b)=a\\times b", weight=1.5)
    add(c, "Fraction irréductible associée", f"\\frac{{{a}}}{{{b}}} = \\frac{{{a // g}}}{{{b // g}}}",
        "On divise numérateur et dénominateur par leur PGCD.")
    return conclude(c, f"\\operatorname{{PGCD}} = {g} \\quad ; \\quad \\operatorname{{PPCM}} = {l}")


@solver("bezout", CAT, "Mathématiques", "Identité de Bézout / inverse modulaire", "Terminale spé–Université",
        [F("a", "a", "35"), F("b", "b", "12")], [{"a": "35", "b": "12"}], ["bezout", "inverse modulaire"])
def bezout(p):
    a, b = _int(p["a"], "a"), _int(p["b"], "b")
    c = new(f"Identité de Bézout pour {a} et {b}", f"au+bv=\\operatorname{{PGCD}}({a},{b})")
    old_r, r, old_s, s, old_t, t_ = a, b, 1, 0, 0, 1
    table = [f"{old_r} & {old_s} & {old_t}"]
    while r:
        q = old_r // r
        old_r, r = r, old_r - q * r
        old_s, s = s, old_s - q * s
        old_t, t_ = t_, old_t - q * t_
        table.append(f"{old_r} & {old_s} & {old_t}")
    add(c, "Algorithme d'Euclide étendu",
        "\\begin{array}{ccc} r & u & v \\\\ \\hline " + " \\\\ ".join(table) + " \\end{array}",
        "On suit en parallèle les restes et les coefficients de Bézout.", weight=2)
    g = abs(old_r)
    u, v = (old_s, old_t) if old_r > 0 else (-old_s, -old_t)
    add(c, "Relation de Bézout", f"{a} \\times ({u}) + {b} \\times ({v}) = {g}",
        f"Vérification : {a * u} + {b * v} = {a * u + b * v}.", weight=2)
    res = f"{a}\\,u + {b}\\,v = {g}\\ \\text{{avec }} u={u},\\ v={v}"
    if g == 1 and b > 1:
        add(c, "Inverse modulaire", f"{a}^{{-1}} \\equiv {u % b} \\pmod{{{b}}}",
            f"Comme PGCD = 1, {a} est inversible modulo {b}.")
    return conclude(c, res)


@solver("factorisation", CAT, "Mathématiques", "Décomposition en facteurs premiers, diviseurs, primalité", "6e–Terminale",
        [F("n", "Entier", "360")], [{"n": "360"}, {"n": "97"}], ["premier", "diviseur", "décomposition"])
def factorisation(p):
    n = _int(p["n"])
    if n < 2:
        raise InputError("Entrez un entier supérieur ou égal à 2.")
    if n > 10**15:
        raise InputError("Nombre trop grand pour une décomposition à la main (maximum : 10^15).")
    c = new(f"Décomposition de {n}", f"n = {n}")
    steps, m = [], n
    for q in sp.primerange(2, int(math.isqrt(n)) + 2):
        while m % q == 0:
            steps.append(f"{m} \\div {q} = {m // q}")
            m //= q
        if m == 1:
            break
    if m > 1:
        steps.append(f"{m} \\text{{ est premier}}")
    add(c, "Divisions successives par les nombres premiers", "\\begin{aligned}" + " \\\\ ".join(steps) + "\\end{aligned}",
        "On divise par 2, 3, 5, 7, ... tant que c'est possible.", weight=2)
    isp = sp.isprime(n)
    add(c, "Primalité", f"{n} \\text{{ est }} " + ("\\text{premier}" if isp else "\\text{composé}"),
        "Il suffit de tester les diviseurs premiers jusqu'à √n." if isp else
        f"Il admet au moins un diviseur autre que 1 et lui-même.")
    divs = sp.divisors(n)
    add(c, f"Diviseurs ({len(divs)})", "\\{" + " ; ".join(map(str, divs)) + "\\}",
        f"Nombre de diviseurs = produit des (exposant + 1) = {len(divs)}.")
    return conclude(c, f"{n} = {_fact_latex(n)}")


@solver("base_conversion", CAT, "Mathématiques", "Numération : changement de base", "Collège–Lycée",
        [F("value", "Nombre", "255"), F("from_base", "Base de départ", "10"), F("to_base", "Base d'arrivée", "2")],
        [{"value": "255", "from_base": "10", "to_base": "2"}, {"value": "1011011", "from_base": "2", "to_base": "10"},
         {"value": "FF", "from_base": "16", "to_base": "8"}], ["base", "binaire", "hexadécimal", "numération"])
def base_conversion(p):
    b1, b2 = _int(p["from_base"]), _int(p["to_base"])
    if not (2 <= b1 <= 36 and 2 <= b2 <= 36):
        raise InputError("Les bases doivent être comprises entre 2 et 36.")
    s = p["value"].strip().upper().replace(" ", "")
    digs = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    try:
        n = int(s, b1)
    except ValueError:
        raise InputError(f"« {p['value']} » n'est pas un nombre valide en base {b1}.")
    c = new(f"({s})₍{b1}₎ vers la base {b2}", f"({s})_{{{b1}}} \\to \\text{{base }} {b2}")
    if b1 != 10:
        terms = [f"{digs.index(ch)} \\times {b1}^{{{len(s) - 1 - i}}}" for i, ch in enumerate(s)]
        add(c, f"Passage en base 10", f"({s})_{{{b1}}} = " + " + ".join(terms) + f" = {n}",
            "Chaque chiffre est multiplié par la puissance de la base correspondant à son rang.", weight=2)
    if b2 != 10:
        q, rows, m = n, [], n
        if m == 0:
            rows.append("0 = " + f"{b2} \\times 0 + 0")
        while m > 0:
            rows.append(f"{m} &= {b2} \\times {m // b2} + {m % b2}")
            m //= b2
        out = ""
        m = n
        while m > 0:
            out = digs[m % b2] + out
            m //= b2
        out = out or "0"
        add(c, f"Divisions successives par {b2}", "\\begin{aligned}" + " \\\\ ".join(rows) + "\\end{aligned}",
            "On lit les restes de bas en haut : le dernier reste est le chiffre de poids fort.", weight=2)
        return conclude(c, f"({s})_{{{b1}}} = ({out})_{{{b2}}}")
    return conclude(c, f"({s})_{{{b1}}} = {n}")


@solver("fractions", CAT, "Mathématiques", "Calcul sur les fractions", "6e–3e",
        [F("expr", "Expression", "3/4 + 5/6 - 1/3", hint="ex. 2/3 * (5/4 - 1/2)")],
        [{"expr": "3/4 + 5/6 - 1/3"}, {"expr": "(2/3) / (4/9)"}], ["fraction"])
def fractions(p):
    from .pro_common import P
    raw = P(p["expr"])
    e = sp.nsimplify(raw, rational=True)
    c = new("Calcul sur les fractions", L(raw))
    atoms = [a for a in raw.atoms(sp.Rational) if not a.is_Integer]
    dens = sorted({int(sp.denom(a)) for a in atoms})
    if len(dens) > 1:
        l = int(sp.ilcm(*dens))
        add(c, "Dénominateur commun", f"\\operatorname{{PPCM}}({', '.join(map(str, dens))}) = {l}",
            "On réduit toutes les fractions au même dénominateur (le plus petit possible : le PPCM).", weight=1.5)
    add(c, "Calcul exact", f"{L(raw)} = {L(e)}", "Opérations effectuées dans l'ordre des priorités (parenthèses, × ÷, puis + −).", weight=2)
    if e.is_Rational and not e.is_Integer:
        g = math.gcd(abs(int(e.p)), int(e.q))
        add(c, "Forme irréductible", f"{L(e)} \\quad (\\operatorname{{PGCD}}={g}\\ \\text{{après simplification}})",
            "La fraction obtenue est irréductible.")
        add(c, "Valeur décimale", f"{L(e)} \\approx {float(e):.6g}".replace(".", "{,}"), "Valeur approchée.", weight=0)
    return conclude(c, L(e))


@solver("div_euclid", CAT, "Mathématiques", "Division euclidienne et congruences", "6e–Terminale",
        [F("a", "Dividende a", "1234"), F("b", "Diviseur b", "17")], [{"a": "1234", "b": "17"}], ["division euclidienne", "modulo", "congruence"])
def div_euclid(p):
    a, b = _int(p["a"], "a"), _int(p["b"], "b")
    if b == 0:
        raise InputError("Le diviseur ne peut pas être nul.")
    q, r = divmod(a, b)
    c = new(f"Division euclidienne de {a} par {b}", f"{a} = {b}q + r")
    add(c, "Quotient et reste", f"{a} = {b} \\times {q} + {r}\\qquad 0 \\le {r} < {abs(b)}",
        "Le reste est toujours positif et strictement inférieur au diviseur.", weight=2)
    add(c, "Congruence", f"{a} \\equiv {r} \\pmod{{{abs(b)}}}", "Deux entiers ont le même reste modulo b s'ils sont congrus.")
    return conclude(c, f"q = {q}\\ ;\\ r = {r}")
