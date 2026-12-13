"""
Corrections prudentes du texte issu d'une reconnaissance optique (OCR).

L'erreur la plus dangereuse est SILENCIEUSE : Tesseract lit x² comme « x*2 », ce qui se résout sans erreur
mais donne une réponse fausse (x*2−5x+6=0 devient −3x+6=0). On ne corrige que des confusions très
improbables en écriture mathématique d'élève, et on SIGNALE le reste pour relecture.
"""
from __future__ import annotations

import re
from typing import List

_FIXES = [
    (re.compile(r"(?<=[A-Za-z)\]])\s*\*\s*([2-9])(?![\d.A-Za-z(])"), r"^\1"),     # x*2 -> x^2 (jamais « 2*x »)
    (re.compile(r"(?<=[A-Za-z)\]])\s*[`´'’]\s*([2-9])(?![\d.A-Za-z(])"), r"^\1"),  # x'2 -> x^2
    (re.compile(r"\bIn(?=\s*[(\[])"), "ln"),                                     # In(x) (i majuscule) -> ln(x)
    (re.compile(r"[—–−‒]"), "-"),
    (re.compile(r"(?<=\d)\s*[xX×]\s*(?=\d)"), "*"),                              # 3 x 4 -> 3*4 (chiffres des deux côtés)
]
_SUSPECT = re.compile(r"(?<![A-Za-z0-9_])[a-zA-Z][23](?![0-9A-Za-z(])")


def fix_ocr_line(line: str) -> str:
    s = line
    for pat, rep in _FIXES:
        s = pat.sub(rep, s)
    return s


def fix_ocr_lines(lines: List[str]) -> List[str]:
    return [fix_ocr_line(l) for l in lines]


def suspicious_exponent(text: str) -> bool:
    """« x2 », « y3 » : exposant probablement perdu (OCR, PDF) -> à faire relire par l'utilisateur."""
    return bool(_SUSPECT.search(text))
