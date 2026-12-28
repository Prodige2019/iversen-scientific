"""
Mode en ligne : assistant de résolution pour les exercices que le moteur symbolique
local ne sait pas traiter (énoncés rédigés, problèmes multi-étapes, démonstrations...).

Règles de conception :
- Le moteur local (SymPy) reste la référence et fonctionne hors-ligne ; ce module n'est
  appelé que sur demande explicite de l'utilisateur, ou en repli quand le moteur échoue.
- La réponse est TOUJOURS étiquetée « non vérifiée par le moteur symbolique » : un
  modèle de langage peut se tromper, l'élève doit le savoir.
- Aucune clé n'est embarquée dans l'application : l'utilisateur fournit la sienne
  (réglages) ou la variable d'environnement IVERSEN_ONLINE_KEY.
- Le transport est injectable (tests sans réseau).
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Callable, Optional

import settings_store

from .models import Correction, Step
from .pro_common import InputError

API_URL = "https://api.anthropic.com/v1/messages"
MODEL = "claude-sonnet-5-5"
API_VERSION = "2023-06-01"
UNVERIFIED = "Réponse de l'assistant en ligne — non vérifiée par le moteur symbolique : contrôlez les calculs."

SYSTEM = (
    "Tu es un professeur de mathématiques, physique et chimie (de la 6e à l'université). "
    "Résous l'exercice en français, rigoureusement, étape par étape, avec la notation française "
    "(intervalles avec crochets tournés vers l'extérieur : ]a ; b[, [a ; b], ]-∞ ; a]...). "
    "Réponds UNIQUEMENT par un objet JSON : "
    '{"title": str, "steps": [{"title": str, "latex": str, "explanation": str}], "final_latex": str}. '
    "Le champ latex contient du LaTeX compatible KaTeX, sans délimiteurs $. "
    "Si l'énoncé est ambigu ou incomplet, dis-le dans la première étape plutôt que d'inventer des données."
)


def default_transport(payload: dict, key: str, timeout: float = 60.0) -> dict:
    req = urllib.request.Request(
        API_URL, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"content-type": "application/json", "x-api-key": key, "anthropic-version": API_VERSION},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - URL constante https
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise InputError("Clé du mode en ligne refusée. Vérifiez-la dans les réglages.")
        if e.code == 429:
            raise InputError("Limite d'utilisation du service en ligne atteinte. Réessayez plus tard.")
        raise InputError(f"Le service en ligne a répondu avec une erreur ({e.code}).")
    except (urllib.error.URLError, TimeoutError, OSError):
        raise InputError("Pas de connexion Internet : le mode en ligne est indisponible. Le moteur local reste utilisable.")


def _extract_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except ValueError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                return json.loads(m.group())
            except ValueError:
                pass
    return {}


def ask_online(problem: str, level: str = "", transport: Optional[Callable] = None) -> Correction:
    key = settings_store.get_online_key()
    if not key:
        raise InputError("Mode en ligne non configuré : ajoutez votre clé dans Réglages.")
    problem = problem.strip()
    if not problem:
        raise InputError("Saisissez l'énoncé à résoudre.")
    if len(problem) > 4000:
        raise InputError("Énoncé trop long (4000 caractères maximum).")
    payload = {
        "model": MODEL, "max_tokens": 3000, "system": SYSTEM,
        "messages": [{"role": "user", "content": (f"Niveau : {level}\n" if level else "") + "Exercice :\n" + problem}],
    }
    data = (transport or default_transport)(payload, key)
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    obj = _extract_json(text)
    c = Correction(exercise_title=obj.get("title") or "Résolution assistée (en ligne)", function_str=problem[:80],
                   subject_line=problem[:120])
    steps = obj.get("steps") or []
    if not steps:
        c.add(Step(title="Réponse", result_latex="\\text{voir ci-dessous}", explanation=text[:3000] or "Réponse vide.", weight=1))
    for s in steps:
        c.add(Step(title=str(s.get("title", "Étape")), result_latex=str(s.get("latex", "")),
                   explanation=str(s.get("explanation", "")), weight=1))
    if obj.get("final_latex"):
        c.add(Step(title="Réponse", result_latex="\\boxed{" + str(obj["final_latex"]) + "}",
                   explanation="Résultat annoncé par l'assistant.", warning=UNVERIFIED, weight=2))
    else:
        c.steps[-1].warning = UNVERIFIED
    c.score = None  # pas de note : rien n'a été vérifié par le moteur
    return c
