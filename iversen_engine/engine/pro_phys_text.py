"""Physique et chimie en TEXTE LIBRE (hors ligne) : « Un train roule à 90 km/h pendant 2 h. Quelle distance ? ».

Principe (sans IA) : on repère les grandeurs avec leurs unités (conversion en unités SI), puis la grandeur
cherchée dans la question, puis on applique la formule de cours qui relie les deux. Si l'énoncé sort de ce cadre
(plusieurs phases, trains qui se croisent, démonstration…), une erreur claire renvoie vers l'assistant en ligne :
on ne devine jamais.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Callable, Dict, List, Optional, Tuple

import sympy as sp

from .pro_common import F, InputError, Lf, NotRecognized, add, conclude, new, solver

SUBJ = "Physique"
G0 = sp.Rational("9.81")


def _asc(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


# ---------------------------------------------------------------------------------------------
# Dimensions : nom -> (symbole, unité SI LaTeX, {unité écrite: facteur vers SI})
# ---------------------------------------------------------------------------------------------
DIMS: Dict[str, Tuple[str, str, Dict[str, sp.Expr]]] = {
    "d": ("d", "m", {"m": 1, "km": 1000, "cm": sp.Rational(1, 100), "mm": sp.Rational(1, 1000)}),
    "t": ("t", "s", {"s": 1, "min": 60, "h": 3600, "ms": sp.Rational(1, 1000), "jours": 86400, "jour": 86400}),
    "v": ("v", "m\\cdot s^{-1}", {"m/s": 1, "km/h": sp.Rational(5, 18), "m.s-1": 1, "m·s-1": 1, "km/s": 1000, "cm/s": sp.Rational(1, 100)}),
    "a": ("a", "m\\cdot s^{-2}", {"m/s²": 1, "m/s2": 1, "m.s-2": 1, "m·s-2": 1}),
    "m": ("m", "kg", {"kg": 1, "g": sp.Rational(1, 1000), "t": 1000, "mg": sp.Rational(1, 10**6)}),
    "F": ("F", "N", {"n": 1, "kn": 1000, "mn": sp.Rational(1, 1000)}),
    "E": ("E", "J", {"j": 1, "kj": 1000, "mj": 10**6, "kwh": 3600000, "wh": 3600, "cal": sp.Rational(4184, 1000), "kcal": 4184}),
    "P": ("P", "W", {"w": 1, "kw": 1000, "mw": 10**6, "ch": sp.Rational(73549875, 100000)}),
    "U": ("U", "V", {"v": 1, "mv": sp.Rational(1, 1000), "kv": 1000}),
    "I": ("I", "A", {"a": 1, "ma": sp.Rational(1, 1000), "ka": 1000}),
    "R": ("R", "\\Omega", {"ω": 1, "ohm": 1, "ohms": 1, "kω": 1000, "kohm": 1000, "mω": 10**6, "Ω": 1, "kΩ": 1000}),
    "p": ("p", "Pa", {"pa": 1, "hpa": 100, "kpa": 1000, "bar": 10**5, "atm": 101325, "mbar": 100}),
    "S": ("S", "m^2", {"m²": 1, "m2": 1, "cm²": sp.Rational(1, 10**4), "cm2": sp.Rational(1, 10**4), "mm²": sp.Rational(1, 10**6), "km²": 10**6}),
    "V": ("V", "m^3", {"m³": 1, "m3": 1, "l": sp.Rational(1, 1000), "ml": sp.Rational(1, 10**6), "cm³": sp.Rational(1, 10**6), "cm3": sp.Rational(1, 10**6), "dm³": sp.Rational(1, 1000)}),
    "f": ("f", "Hz", {"hz": 1, "khz": 1000, "mhz": 10**6}),
    "n": ("n", "mol", {"mol": 1, "mmol": sp.Rational(1, 1000), "kmol": 1000}),
    "M": ("M", "g\\cdot mol^{-1}", {"g/mol": 1, "g.mol-1": 1, "kg/mol": 1000}),
    "C": ("C", "mol\\cdot L^{-1}", {"mol/l": 1, "mol.l-1": 1, "mmol/l": sp.Rational(1, 1000)}),
    "rho": ("\\rho", "kg\\cdot m^{-3}", {"kg/m³": 1, "kg/m3": 1, "g/cm³": 1000, "g/cm3": 1000, "g/ml": 1000, "kg/l": 1000, "g/l": 1}),
}
# les unités ambiguës (n, a, v, w, j, m, ω…) sont comparées sans casse après normalisation ; « Ω » est géré à part.

_UNITS: List[Tuple[str, str]] = []                 # (unité, dimension), plus longues d'abord
for _d, (_s, _u, _m) in DIMS.items():
    for _k in _m:
        _UNITS.append((_k, _d))
_UNITS.sort(key=lambda x: -len(x[0]))

_NUM = r"[-+]?\d+(?:[.,]\d+)?(?:\s*(?:[x×*]|\\times)\s*10\s*\^?\s*\{?[-−]?\d+\}?)?"


def _to_num(s: str) -> sp.Expr:
    s = s.replace(",", ".").replace(" ", "").replace("−", "-").replace("\\times", "x")
    m = re.fullmatch(r"([-+]?\d+(?:\.\d+)?)(?:[x×*]10\^?\{?(-?\d+)\}?)?", s)
    if not m:
        raise InputError(f"Nombre illisible : « {s} ».")
    v = sp.Rational(m.group(1))
    if m.group(2):
        if abs(int(m.group(2))) > 30:
            raise InputError("Puissance de dix trop grande.")
        v *= sp.Integer(10) ** int(m.group(2))
    return v


def _unit_re() -> str:
    alts = []
    for u, _ in _UNITS:
        alts.append(re.escape(u))
    alts.append("Ω")
    return "(?:" + "|".join(sorted(set(alts), key=lambda x: -len(x))) + ")"


_QRE = re.compile(rf"(?P<num>{_NUM})\s*(?P<unit>{_unit_re()})(?![A-Za-zÀ-ÿ])", re.I)


def extract_quantities(text: str) -> List[Tuple[str, sp.Expr, str, sp.Expr]]:
    """[(dimension, valeur SI, texte lu, valeur écrite)] dans l'ordre du texte."""
    t = text.replace("²", "²").replace("³", "³")
    t = re.sub(r"(?<=\d)\s+(?=\d{3}\b)", "", t)                 # « 1 200 m » -> 1200 m
    out = []
    for m in _QRE.finditer(t):
        raw_u = m.group("unit")
        low = raw_u.lower() if raw_u not in ("Ω", "kΩ") else raw_u
        dim = None
        for u, d in _UNITS:
            if u == low or u == raw_u:
                dim = d
                break
        if dim is None and raw_u == "Ω":
            dim = "R"
        if dim is None:
            continue
        # « 9,81 m/s² » = accélération ; « m » = mètre sauf « mol/L »
        unit_key = raw_u if raw_u in DIMS[dim][2] else low
        val = _to_num(m.group("num"))
        out.append((dim, val * DIMS[dim][2][unit_key], m.group(0).strip(), val))
    return out


# ---------------------------------------------------------------------------------------------
# Formules : cible, entrées requises, fonction, LaTeX de la formule
# ---------------------------------------------------------------------------------------------
class Law:
    def __init__(self, target: str, needs: List[str], fn: Callable, latex: str, name: str, defaults: Optional[Dict[str, sp.Expr]] = None):
        self.target, self.needs, self.fn, self.latex, self.name, self.defaults = target, needs, fn, latex, name, defaults or {}


def _sqrt(x):
    return sp.sqrt(x)


LAWS: List[Law] = [
    Law("v", ["d", "t"], lambda d, t: d / t, "v = \\dfrac{d}{t}", "Vitesse moyenne"),
    Law("d", ["v", "t"], lambda v, t: v * t, "d = v\\,t", "Distance parcourue à vitesse constante"),
    Law("t", ["d", "v"], lambda d, v: d / v, "t = \\dfrac{d}{v}", "Durée d'un trajet"),
    Law("F", ["m", "a"], lambda m, a: m * a, "F = m\\,a", "2e loi de Newton"),
    Law("m", ["F", "a"], lambda F_, a: F_ / a, "m = \\dfrac{F}{a}", "2e loi de Newton"),
    Law("a", ["F", "m"], lambda F_, m: F_ / m, "a = \\dfrac{F}{m}", "2e loi de Newton"),
    Law("F", ["m"], lambda m, g: m * g, "P = m\\,g", "Poids", {"g": G0}),
    Law("E", ["m", "v"], lambda m, v: m * v**2 / 2, "E_c = \\tfrac12 m v^2", "Énergie cinétique"),
    Law("v", ["E", "m"], lambda E, m: _sqrt(2 * E / m), "v = \\sqrt{\\dfrac{2E_c}{m}}", "Vitesse d'après l'énergie cinétique"),
    Law("E", ["m", "d"], lambda m, h, g: m * g * h, "E_p = m\\,g\\,h", "Énergie potentielle de pesanteur", {"g": G0}),
    Law("E", ["F", "d"], lambda F_, d: F_ * d, "W = F\\,d", "Travail d'une force constante (force // déplacement)"),
    Law("E", ["P", "t"], lambda P_, t: P_ * t, "E = P\\,t", "Énergie consommée"),
    Law("P", ["E", "t"], lambda E, t: E / t, "P = \\dfrac{E}{t}", "Puissance"),
    Law("t", ["E", "P"], lambda E, P_: E / P_, "t = \\dfrac{E}{P}", "Durée"),
    Law("P", ["U", "I"], lambda U_, I_: U_ * I_, "P = U\\,I", "Puissance électrique"),
    Law("U", ["R", "I"], lambda R_, I_: R_ * I_, "U = R\\,I", "Loi d'Ohm"),
    Law("I", ["U", "R"], lambda U_, R_: U_ / R_, "I = \\dfrac{U}{R}", "Loi d'Ohm"),
    Law("R", ["U", "I"], lambda U_, I_: U_ / I_, "R = \\dfrac{U}{I}", "Loi d'Ohm"),
    Law("I", ["P", "U"], lambda P_, U_: P_ / U_, "I = \\dfrac{P}{U}", "Puissance électrique"),
    Law("rho", ["m", "V"], lambda m, V: m / V, "\\rho = \\dfrac{m}{V}", "Masse volumique"),
    Law("m", ["rho", "V"], lambda r, V: r * V, "m = \\rho\\,V", "Masse volumique"),
    Law("V", ["m", "rho"], lambda m, r: m / r, "V = \\dfrac{m}{\\rho}", "Masse volumique"),
    Law("p", ["F", "S"], lambda F_, S_: F_ / S_, "p = \\dfrac{F}{S}", "Pression"),
    Law("F", ["p", "S"], lambda p_, S_: p_ * S_, "F = p\\,S", "Pression"),
    Law("p", ["m", "S", "g"], lambda m, S_, g: m * g / S_, "p = \\dfrac{m\\,g}{S}", "Pression exercée par un poids", {"g": G0}),
    Law("n", ["m", "M"], lambda m, M: m * 1000 / M, "n = \\dfrac{m}{M}", "Quantité de matière (m en g, M en g/mol)"),
    Law("m", ["n", "M"], lambda n, M: n * M / 1000, "m = n\\,M", "Masse d'après la quantité de matière"),
    Law("C", ["n", "V"], lambda n, V: n / (V * 1000), "C = \\dfrac{n}{V}", "Concentration molaire (V en L)"),
    Law("n", ["C", "V"], lambda C_, V: C_ * V * 1000, "n = C\\,V", "Quantité de matière en solution"),
    Law("f", ["t"], lambda t: 1 / t, "f = \\dfrac1T", "Fréquence d'après la période"),
    Law("t", ["f"], lambda f: 1 / f, "T = \\dfrac1f", "Période"),
]
# lois à 3 entrées (g par défaut) : réécriture des lambdas avec défauts
LAWS[6] = Law("F", ["m", "g"], lambda m, g: m * g, "P = m\\,g", "Poids", {"g": G0})
LAWS[9] = Law("E", ["m", "h", "g"], lambda m, h, g: m * g * h, "E_p = m\\,g\\,h", "Énergie potentielle de pesanteur", {"g": G0})

# Mots de la question -> dimension cherchée
TARGETS: List[Tuple[str, str]] = [
    (r"energie cinetique|\bec\b", "E_kin"), (r"energie potentielle|\bep\b", "E_pot"), (r"travail", "E_work"),
    (r"energie|consomm", "E"), (r"puissance", "P"), (r"poids", "poids"),
    (r"vitesse", "v"), (r"acceleration", "a"), (r"distance|parcourt|parcourue|longueur|hauteur|altitude|trajet est", "d"),
    (r"duree|combien de temps|temps|quand|mettre|periode", "t"), (r"\bforce\b|intensite de la force", "F"),
    (r"masse volumique|densite", "rho"), (r"\bmasse\b|combien pese", "m"), (r"pression", "p"),
    (r"tension|difference de potentiel", "U"), (r"intensite|courant", "I"), (r"resistance", "R"),
    (r"quantite de matiere|nombre de moles?", "n"), (r"concentration", "C"), (r"frequence", "f"), (r"volume", "V"),
]


def _find_target(question: str) -> Optional[str]:
    """Grandeur cherchée = le mot-clé qui vient EN PREMIER dans la question après « quelle / combien de / calculer… ».
    (« Combien de temps pour parcourir 450 km ? » -> durée, pas distance.)"""
    q = _asc(question)
    mk = re.search(r"\b(?:quel(?:le)?s?|combien(?: de| d')?|calcul\w*|determin\w*|trouv\w*|donn\w*|exprim\w*|en deduire|deduire|evaluer)\b", q)
    start = mk.end() if mk else 0
    best = None
    for idx, (pat, tgt) in enumerate(TARGETS):
        m = re.search(pat, q[start:])
        if m and (best is None or (m.start(), idx) < best[0]):
            best = ((m.start(), idx), tgt)
    return best[1] if best else None


def _question_part(text: str) -> str:
    sents = re.split(r"(?<=[.?!])\s+", text.strip())
    qs = [s for s in sents if "?" in s or re.search(r"(?i)\b(calculer|calculez|d[ée]terminer|d[ée]terminez|quel(?:le)?s?|combien|trouver|donner)\b", s)]
    return " ".join(qs) if qs else text


@solver("phys_text", "Mécanique", SUBJ, "Problème de physique rédigé (texte libre)", "Collège–Lycée",
        [F("enonce", "Énoncé", "Un train roule à 90 km/h pendant 2 h. Quelle distance parcourt-il ?", "textarea",
           hint="Écrivez les données avec leurs unités et la question.")],
        [{"enonce": "Un train roule à 90 km/h pendant 2 h. Quelle distance parcourt-il ?"},
         {"enonce": "Une voiture de 1200 kg roule à 20 m/s. Calculer son énergie cinétique."},
         {"enonce": "Un radiateur de 1500 W fonctionne pendant 3 h. Quelle énergie consomme-t-il ?"},
         {"enonce": "Une résistance de 220 Ω est soumise à une tension de 12 V. Quelle est l'intensité du courant ?"}],
        ["problème", "énoncé", "texte", "train", "voiture", "vitesse", "distance", "ohm", "énergie"])
def phys_text(p):
    text = p["enonce"]
    quants = extract_quantities(text)
    if not quants:
        raise NotRecognized("Aucune grandeur avec unité reconnue (ex. « 90 km/h », « 2 h », « 12 V »). Écrivez les données avec leurs unités.")
    tgt = _find_target(_question_part(text))
    if tgt is None:
        raise NotRecognized("Je ne trouve pas la grandeur demandée dans la question. Terminez l'énoncé par une question claire (ex. « Quelle distance parcourt-il ? »).")
    # première valeur rencontrée pour chaque dimension
    have: Dict[str, Tuple[sp.Expr, str, sp.Expr]] = {}
    repeated = set()
    for dim, si, raw, written in quants:
        if dim in have:
            repeated.add(dim)
        else:
            have[dim] = (si, raw, written)
    # « g = 9,81 m/s² » : accélération de la pesanteur
    g = G0
    if "a" in have and re.search(r"(?i)\bg\s*=|pesanteur", text):
        g = have.pop("a")[0]
    # cible -> dimension + loi
    want = {"E_kin": "E", "E_pot": "E", "E_work": "E", "poids": "F"}.get(tgt, tgt)
    cands = [L_ for L_ in LAWS if L_.target == want]
    if tgt == "E_kin":
        cands = [L_ for L_ in cands if L_.name == "Énergie cinétique"]
    elif tgt == "E_pot":
        cands = [L_ for L_ in cands if "potentielle" in L_.name]
    elif tgt == "E_work":
        cands = [L_ for L_ in cands if L_.name.startswith("Travail")]
    elif tgt == "poids":
        cands = [L_ for L_ in cands if L_.name == "Poids"]
    elif tgt == "d" and "d" in have and "h" in _asc(text) and re.search(r"hauteur|altitude", _asc(_question_part(text))):
        pass
    # altitude / hauteur : la dimension « longueur » sert pour h
    avail = dict(have)
    avail["h"] = have["d"] if "d" in have else None
    chosen = None
    for L_ in cands:
        if all((n in avail and avail[n] is not None) or n in L_.defaults or (n == "g") for n in L_.needs):
            if L_.name == "Énergie potentielle de pesanteur" and "d" not in have:
                continue
            chosen = L_
            break
    if chosen is None:
        miss = {L_.name: [n for n in L_.needs if n not in avail and n not in L_.defaults] for L_ in cands} or {}
        raise NotRecognized("Données insuffisantes ou énoncé hors du cadre « une formule de cours » : grandeur cherchée reconnue, "
                         "mais il manque des valeurs avec unités. Utilisez l'assistant en ligne pour un problème en plusieurs phases.")
    for dim in chosen.needs:
        if dim in repeated and dim not in ("g",):
            raise NotRecognized("Plusieurs valeurs de la même grandeur dans l'énoncé (problème en plusieurs phases ?) : "
                             "je ne devine pas laquelle utiliser. Précisez un seul cas ou utilisez l'assistant en ligne.")
    args = []
    for n in chosen.needs:
        if n == "g":
            args.append(g)
        elif n == "h":
            args.append(avail["h"][0])
        else:
            args.append(avail[n][0])
    val = chosen.fn(*args)

    c = new(chosen.name, "\\text{Problème rédigé : lecture des données, formule, application numérique}")
    # 1. données
    rows = []
    for n in chosen.needs:
        if n == "g":
            rows.append(f"g = {Lf(g, 4)}\\ \\mathrm{{m\\cdot s^{{-2}}}}")
            continue
        sym, unit, _ = DIMS["d" if n == "h" else n]
        v_si = avail["h"][0] if n == "h" else avail[n][0]
        raw = (avail["h"][1] if n == "h" else avail[n][1])
        rows.append(f"{'h' if n == 'h' else sym} = {Lf(v_si, 6)}\\ \\mathrm{{{unit}}}" + (f"\\quad(\\text{{lu : {raw}}})" if raw else ""))
    add(c, "Données (converties en unités SI)", "\\begin{aligned}" + "\\\\".join(rows) + "\\end{aligned}",
        "On relève les valeurs et on les convertit en unités du Système International avant de calculer.", weight=1.5)
    tsym = {"E_kin": "E_c", "E_pot": "E_p", "E_work": "W", "poids": "P"}.get(tgt, DIMS[want][0])
    add(c, "Grandeur cherchée", tsym, "Repérée dans la question de l'énoncé.", weight=0.5)
    add(c, "Formule du cours", chosen.latex, chosen.name + ".", chosen.latex, weight=1.5)
    unit = DIMS[want][1]
    add(c, "Application numérique", f"{tsym} = {Lf(val, 6)}\\ \\mathrm{{{unit}}}", "On remplace par les valeurs en unités SI.", weight=2)
    nice = _pretty(want, val)
    return conclude(c, f"{tsym} = {nice}", "Résultat avec son unité.")


def _pretty(dim: str, v) -> str:
    unit = DIMS[dim][1]
    base = f"{Lf(v, 4)}\\ \\mathrm{{{unit}}}"
    x = float(v)
    extra = []
    if dim == "v":
        extra.append(f"{Lf(v * 18 / 5, 4)}\\ \\mathrm{{km\\cdot h^{{-1}}}}")
    elif dim == "d" and abs(x) >= 1000:
        extra.append(f"{Lf(v / 1000, 4)}\\ \\mathrm{{km}}")
    elif dim == "t" and abs(x) >= 120:
        extra.append(f"{Lf(v / 3600, 4)}\\ \\mathrm{{h}}" if abs(x) >= 3600 else f"{Lf(v / 60, 4)}\\ \\mathrm{{min}}")
    elif dim == "E" and abs(x) >= 1000:
        extra.append(f"{Lf(v / 1000, 4)}\\ \\mathrm{{kJ}}")
        if abs(x) >= 3.6e6:
            extra.append(f"{Lf(v / 3600000, 4)}\\ \\mathrm{{kWh}}")
    elif dim == "P" and abs(x) >= 1000:
        extra.append(f"{Lf(v / 1000, 4)}\\ \\mathrm{{kW}}")
    return base + ("".join(" = " + e for e in extra))


# ---------------------------------------------------------------------------------------------
# Détection d'un énoncé de physique rédigé (utilisé par le routeur)
# ---------------------------------------------------------------------------------------------
def looks_like_phys_text(raw: str) -> bool:
    if len(re.findall(r"[A-Za-zÀ-ÿ]{3,}", raw)) < 4:
        return False
    try:
        q = extract_quantities(raw)
    except InputError:
        return False
    if not q:
        return False
    return _find_target(_question_part(raw)) is not None
