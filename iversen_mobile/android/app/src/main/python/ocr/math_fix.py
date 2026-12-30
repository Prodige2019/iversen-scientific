"""Corrections des confusions OCR les plus fréquentes sur du texte mathématique (liste volontairement prudente :
chaque règle ne s'applique que dans un contexte où l'erreur est quasi certaine)."""
from __future__ import annotations

import re

_SIMPLE = {"×": "*", "·": "*", "÷": "/", "—": "-", "–": "-", "−": "-", "‒": "-", "“": '"', "”": '"', "‘": "'", "’": "'", "´": "'", "`": "'",
           "＝": "=", "（": "(", "）": ")", "‹": "<", "›": ">", "≠": "!="}


def fix_line(line: str) -> str:
    s = line
    for a, b in _SIMPLE.items():
        s = s.replace(a, b)
    s = re.sub(r"\b[I1|]n\s*\(", "ln(", s)                       # In( / 1n( / |n(  ->  ln(
    s = re.sub(r"\b[Il1]im\b", "lim", s)                         # Iim -> lim
    s = re.sub(r"(?<=\d)[OoQ](?=\d|\b)(?![A-Za-z])", "0", s)      # 1O -> 10
    s = re.sub(r"(?<![A-Za-z])[OQ](?=\d)", "0", s)                # O5 -> 05
    s = re.sub(r"(?<=\d)[lI|](?=\d)", "1", s)                     # 2l3 -> 213
    s = re.sub(r"(?<=\d)S(?=\d)", "5", s)
    s = re.sub(r"(\d)\s*[Il]\s*\)", r"\1)", s) if re.match(r"^\s*\d\s*[Il]\s*\)", s) else s   # « 1l) » -> « 1) »
    s = re.sub(r"^\s*(\d{1,2})\s*[\]}]\s", r"\1) ", s)            # « 1] » -> « 1) »
    if s.count("|") % 2 == 1:                                    # bord de tableau / trait vertical parasite
        s = re.sub(r"^\s*\|\s*|\s*\|\s*$", " ", s, count=1)
    # exposant perdu : « x*2 », « x 2 », « x"2 » après une variable isolée => x^2 (en saisie manuelle on écrit 2x, pas x*2)
    s = re.sub(r"(?<![A-Za-z0-9])([a-zA-Z])\s*(?:\*|\"|'|`)\s*([2-9])(?![\d.])", r"\1^\2", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    s = re.sub(r"\b(R[ée]soudre|Calculer|D[ée]river|Simplifier|D[ée]velopper|Factoriser|D[ée]terminer|[ÉE]tudier|Trouver)(?=[a-z](?![a-zà-ÿ])|[0-9(\-])", r"\1 ", s)   # « Résoudrex+1=4 »
    s = re.sub(r"(?<![A-Za-zÀ-ÿ])[fFJ](?=\s+de\s+-?\d+\s+[àa]\s+-?\d+\s+de\b)", "∫", s)          # « f de 0 à 1 de x² dx »
    s = re.sub(r"\b(lim\s*[a-z])\s*(?:>|-+>?|=)\s*([+-]?\s*(?:0{2}|oo|co|OO|00|∞|\d+))", lambda m: m.group(1) + "→" + re.sub(r"(?:0{2}|oo|co|OO)$|(?<=\+)0$", "∞", m.group(2).replace(" ", "")), s)
    s = re.sub(r"(?<![A-Za-z])e\s*\*\s*\(\s*([-+]?[^)]*)\)", r"e^(\1)", s)                       # e*(-x) -> e^(-x)
    s = re.sub(r"(?<=[;,]\s)(\d*)\s*[nmrπ]\s*(?=[\]\[)])", lambda m: (m.group(1) or "") + "π", s) if re.search(r"[\[(][^\]\[)]*;", s) else s
    # parenthèses : « ( » mal lu « { » ou « [ » seulement si déséquilibre évident
    if s.count("(") != s.count(")") and (("{" in s or "}" in s) and s.count("{") + s.count("(") == s.count("}") + s.count(")")):
        s = s.replace("{", "(").replace("}", ")")
    return s


def fix_text(text: str) -> str:
    return "\n".join(fix_line(l) for l in text.replace("\r", "").split("\n") if l.strip())
