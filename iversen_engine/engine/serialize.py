"""Sérialisation d'une Correction en structure JSON-compatible (pour l'API)."""
import re
from typing import Any, Dict, Optional
from .models import Correction

_REPLACEMENTS = [
    (re.compile(r"\\text\{for\}\\:\s*"), r"\\text{si } "),
    (re.compile(r"\\text\{otherwise\}"), r"\\text{sinon}"),
    (re.compile(r"\\tilde\{\\infty\}"), r"\\text{non défini}"),
    (re.compile(r"\\log\{"), r"\\ln{"),
    (re.compile(r"(?<![-+\w\\])(=|\\to|\\rightarrow)\s*\\infty"), r"\1 +\\infty"),
    (re.compile(r"\\text\{ and \}"), r"\\text{ et }"),
    (re.compile(r"\(en ([+-])oo\)"), r"(en \1\\infty)"),
]


def french_latex(s: Optional[str]) -> Optional[str]:
    """Dernière passe de présentation : remplace les mots anglais que SymPy insère dans
    son LaTeX (for / otherwise), signe les ±∞ et utilise ln plutôt que log."""
    if not s:
        return s
    for pat, rep in _REPLACEMENTS:
        s = pat.sub(rep, s)
    s = s.replace("\\text{si } x = ", "\\text{si } x = ")
    return s


def correction_to_dict(correction: Correction) -> Dict[str, Any]:
    return {
        "exercise_title": correction.exercise_title,
        "function_str": correction.function_str,
        "subject_line": correction.subject_line,
        "score": correction.score,
        "score_max": correction.score_max,
        "figure": getattr(correction, "figure", None),
        "steps": [
            {
                "title": s.title,
                "result_latex": french_latex(s.result_latex),
                "explanation": s.explanation,
                "rule_recalled": french_latex(s.rule_recalled),
                "warning": s.warning,
                "is_complete": s.is_complete,
                "weight": s.weight,
            }
            for s in correction.steps
        ],
    }
