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

# Fournisseurs. Par défaut : Google Gemini, GRATUIT sans carte bancaire (clé sur https://aistudio.google.com/apikey).
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_MODELS = ["gemini-flash-latest", "gemini-flash-lite-latest", "gemini-2.5-flash", "gemini-2.5-flash-lite"]  # repli statique
GEMINI_LIST_URL = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200"
_gemini_cache: dict = {}
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODELS = ["qwen/qwen3.8-27b"]
PROVIDER_LABELS = {"gemini": "Google Gemini (gratuit)", "groq": "Groq (gratuit)", "openai": "Compatible OpenAI (URL personnalisée)",
                   "anthropic": "Anthropic Claude (payant)"}


def detect_provider(key: str, configured: str = "auto") -> str:
    """Le fournisseur se déduit de la clé : AIza… = Gemini, gsk_… = Groq, sk-ant-… = Anthropic, sk-… = compatible OpenAI."""
    if configured and configured != "auto":
        return configured
    k = (key or "").strip()
    if k.startswith("sk-ant"):
        return "anthropic"
    if k.startswith("gsk_"):
        return "groq"
    if k.startswith(("sk-or-", "sk-proj-", "sk-")):
        return "openai"
    return "gemini"


SYSTEM = (
    "Tu es un professeur de mathématiques, physique et chimie (de la 6e à l'université). "
    "Résous l'exercice en français, rigoureusement, étape par étape, avec la notation française "
    "(intervalles avec crochets tournés vers l'extérieur : ]a ; b[, [a ; b], ]-∞ ; a]...). "
    "Réponds UNIQUEMENT par un objet JSON : "
    '{"title": str, "steps": [{"title": str, "latex": str, "explanation": str}], "final_latex": str}. '
    "Le champ latex contient du LaTeX compatible KaTeX, sans délimiteurs $. "
    "Si l'énoncé est ambigu ou incomplet, dis-le dans la première étape plutôt que d'inventer des données."
)


def _http_json(url: str, body: dict, headers: dict, timeout: float) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"content-type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - URL https fixée par le fournisseur
        return json.loads(r.read().decode("utf-8"))


def _blocks(payload: dict):
    """Contenu neutre du payload (format Anthropic) : (system, texte, [(mime, base64)])."""
    content = payload["messages"][0]["content"]
    if isinstance(content, str):
        return payload.get("system", ""), content, []
    text, imgs = "", []
    for b in content:
        if b.get("type") == "text":
            text += b.get("text", "")
        elif b.get("type") == "image":
            imgs.append((b["source"]["media_type"], b["source"]["data"]))
    return payload.get("system", ""), text, imgs


def _gemini_candidates(key: str, timeout: float = 15.0) -> list:
    """Modèles Flash réellement disponibles pour cette clé (ListModels), du plus récent au plus ancien ; les noms de
    modèles changent souvent, on ne se fie donc pas à une liste figée. Repli : liste statique."""
    if key in _gemini_cache:
        return _gemini_cache[key]
    names: list = []
    try:
        req = urllib.request.Request(GEMINI_LIST_URL, headers={"x-goog-api-key": key})
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
            data = json.loads(r.read().decode("utf-8"))
        scored = []
        for m in data.get("models", []):
            n = str(m.get("name", "")).replace("models/", "")
            if "generateContent" not in (m.get("supportedGenerationMethods") or []):
                continue
            if "flash" not in n or re.search(r"image|tts|live|audio|embed|thinking|robotics|computer|exp", n):
                continue
            v = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
            ver = float(v.group(1)) if v else 0.0
            scored.append((0 if "preview" not in n else 1, 1 if "lite" in n else 0, -ver, n))
        names = [n for *_, n in sorted(scored)]
    except Exception:  # noqa: BLE001 - réseau, clé, format : on retombe sur la liste statique
        names = []
    out = list(dict.fromkeys(GEMINI_MODELS[:2] + names[:6] + GEMINI_MODELS[2:]))
    if names:
        _gemini_cache[key] = out
    return out


def _call_gemini(payload: dict, key: str, model: str, timeout: float) -> dict:
    system, text, imgs = _blocks(payload)
    parts = [{"inlineData": {"mimeType": m, "data": d}} for m, d in imgs] + [{"text": text}]
    cfg = {"maxOutputTokens": int(payload.get("max_tokens", 3000)), "temperature": 0.2}
    if "objet JSON" in system:
        cfg["responseMimeType"] = "application/json"
    body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": parts}], "generationConfig": cfg}
    data = _http_json(GEMINI_URL.format(model=model), body, {"x-goog-api-key": key}, timeout)
    cands = data.get("candidates") or []
    if not cands:
        why = (data.get("promptFeedback") or {}).get("blockReason")
        raise InputError("Le service a refusé de répondre" + (f" ({why})." if why else "."))
    txt = "".join(p.get("text", "") for p in (cands[0].get("content") or {}).get("parts", []) if isinstance(p, dict))
    return {"content": [{"type": "text", "text": txt}]}


def _call_openai_compat(payload: dict, key: str, model: str, url: str, timeout: float) -> dict:
    system, text, imgs = _blocks(payload)
    user = [{"type": "text", "text": text}] + [{"type": "image_url", "image_url": {"url": f"data:{m};base64,{d}"}} for m, d in imgs]
    body = {"model": model, "max_tokens": int(payload.get("max_tokens", 3000)), "temperature": 0.2,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user if imgs else text}]}
    data = _http_json(url, body, {"authorization": f"Bearer {key}"}, timeout)
    txt = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    return {"content": [{"type": "text", "text": txt}]}


def _call_anthropic(payload: dict, key: str, timeout: float) -> dict:
    return _http_json(API_URL, payload, {"x-api-key": key, "anthropic-version": API_VERSION}, timeout)


def default_transport(payload: dict, key: str, timeout: float = 60.0) -> dict:
    """Envoie la requête au fournisseur déduit de la clé (Gemini par défaut) et renvoie une réponse au format
    {"content": [{"type": "text", "text": ...}]}. Gemini : si un modèle est introuvable ou son quota atteint,
    le suivant de la liste est essayé."""
    cfg = settings_store.get_online_config()
    provider = detect_provider(key, cfg["provider"])
    try:
        if provider == "anthropic":
            return _call_anthropic(payload, key, timeout)
        if provider == "gemini":
            models = [cfg["model"]] if cfg["model"] else _gemini_candidates(key)
            last: Optional[urllib.error.HTTPError] = None
            for m in models:
                try:
                    return _call_gemini(payload, key, m, timeout)
                except urllib.error.HTTPError as e:
                    if e.code in (404, 429, 500, 503) and m != models[-1]:
                        last = e
                        continue
                    raise
            raise last  # type: ignore[misc]
        url = cfg["base_url"] or GROQ_URL
        model = cfg["model"] or (GROQ_MODELS[0] if provider == "groq" else "")
        if not model:
            raise InputError("Indiquez le nom du modèle dans les réglages du mode en ligne.")
        return _call_openai_compat(payload, key, model, url, timeout)
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "ignore").lower()
        except Exception:  # noqa: BLE001
            pass
        if e.code in (401, 403) or (e.code == 400 and provider == "gemini" and ("api key" in detail or not detail)):
            raise InputError("Clé du mode en ligne refusée. Vérifiez-la dans les réglages.")
        if e.code == 429:
            raise InputError("Quota gratuit atteint pour le moment. Réessayez dans quelques minutes (ou demain).")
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


_IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024

SYSTEM_PHOTO = SYSTEM + (
    " L'énoncé t'est fourni sous forme de PHOTO (page d'exercices, éventuellement manuscrite). "
    "S'il y a plusieurs exercices ou questions, traite-les TOUS, dans l'ordre, en une étape-titre par question "
    "(« Exercice 1 – question 2 », …). Si une partie de la photo est illisible, signale-le dans une étape au lieu d'inventer."
)


def ask_online(problem: str, level: str = "", transport: Optional[Callable] = None,
               image_b64: Optional[str] = None, image_type: str = "image/png") -> Correction:
    key = settings_store.get_online_key()
    if not key:
        raise InputError("Mode en ligne non configuré : ajoutez votre clé dans Réglages.")
    problem = (problem or "").strip()
    if not problem and not image_b64:
        raise InputError("Saisissez l'énoncé à résoudre.")
    if len(problem) > 4000:
        raise InputError("Énoncé trop long (4000 caractères maximum).")
    head = (f"Niveau : {level}\n" if level else "")
    if image_b64:
        if image_type not in _IMAGE_TYPES:
            raise InputError("Format d'image non pris en charge (PNG, JPEG, WebP ou GIF).")
        if len(image_b64) * 3 // 4 > MAX_IMAGE_BYTES:
            raise InputError("Image trop volumineuse pour le mode en ligne (5 Mo maximum).")
        content = [
            {"type": "image", "source": {"type": "base64", "media_type": image_type, "data": image_b64}},
            {"type": "text", "text": head + "Résous tous les exercices de cette photo." + (f"\nPrécision de l'élève : {problem}" if problem else "")},
        ]
    else:
        content = head + "Exercice :\n" + problem
    payload = {
        "model": MODEL, "max_tokens": 6000 if image_b64 else 3000, "system": SYSTEM_PHOTO if image_b64 else SYSTEM,
        "messages": [{"role": "user", "content": content}],
    }
    data = (transport or default_transport)(payload, key)
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    obj = _extract_json(text)
    label = problem or "Photo d'exercices"
    c = Correction(exercise_title=obj.get("title") or "Résolution assistée (en ligne)", function_str=label[:80],
                   subject_line=label[:120])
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


SYSTEM_TRANSCRIBE = (
    "Tu es un lecteur optique de documents de mathématiques, physique et chimie, y compris écrits à la main. "
    "Recopie FIDÈLEMENT tous les énoncés visibles, sans les résoudre. Une ligne par question, numérotée comme sur la page "
    "(1), 2), a)...). Écris les formules en texte linéaire : fractions (a+b)/(c+d), puissances x^2, racines sqrt(x), "
    "pi, ln(x), exp(x), intégrales int(f(x),x,a,b), indices u_n. Garde les unités et les mots de la question. "
    "Réponds UNIQUEMENT par le texte transcrit, sans commentaire ni balises."
)


def transcribe_image(image_b64: str, image_type: str = "image/png", transport: Optional[Callable] = None) -> str:
    """Lecture d'une photo (manuscrit compris) par l'assistant : on récupère seulement le TEXTE des énoncés ;
    la résolution est ensuite faite par le moteur local, donc vérifiée."""
    key = settings_store.get_online_key()
    if not key:
        raise InputError("Mode en ligne non configuré : ajoutez votre clé dans Réglages.")
    if image_type not in _IMAGE_TYPES:
        raise InputError("Format d'image non pris en charge (PNG, JPEG, WebP ou GIF).")
    if len(image_b64) * 3 // 4 > MAX_IMAGE_BYTES:
        raise InputError("Image trop volumineuse pour le mode en ligne (5 Mo maximum).")
    payload = {
        "model": MODEL, "max_tokens": 2500, "system": SYSTEM_TRANSCRIBE,
        "messages": [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": image_type, "data": image_b64}},
            {"type": "text", "text": "Transcris les énoncés de cette image."}]}],
    }
    data = (transport or default_transport)(payload, key)
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()
    if not text:
        raise InputError("L'assistant n'a rien lu sur cette image.")
    return text[:8000]


SYSTEM_FORMALIZE = (
    "Tu transformes un énoncé de mathématiques, physique ou chimie (rédigé, en plusieurs étapes) en une LISTE de sous-problèmes "
    "que le moteur de calcul local sait résoudre. Ne résous RIEN toi-même. Chaque sous-problème est une commande courte et "
    "autonome en français, avec des formules en texte linéaire, par exemple : « Résoudre x^2-5x+6=0 », « Dériver x*exp(-x) », "
    "« Calculer int(x^2,x,0,1) », « Résoudre 90*t=450 », « Calculer 0.5*1200*20^2 ». Remplace les inconnues par leurs "
    "valeurs numériques quand l'énoncé les donne ; pour une mise en équation, écris l'équation. Les sous-problèmes sont dans "
    "l'ordre de résolution. Réponds UNIQUEMENT par du JSON : {\"problems\":[{\"label\":\"...\",\"command\":\"...\"}]}."
)


def formalize(statement: str, transport: Optional[Callable] = None, timeout: float = 60.0) -> list:
    """Énoncé rédigé -> liste de commandes {label, command}. L'assistant ne fait QUE traduire ; chaque commande est ensuite
    résolue (et donc vérifiée) par le moteur local."""
    key = settings_store.get_online_key()
    if not key:
        raise InputError("Mode en ligne non configuré : ajoutez votre clé dans Réglages.")
    statement = (statement or "").strip()
    if not statement:
        raise InputError("Énoncé vide.")
    payload = {"model": MODEL, "max_tokens": 1500, "system": SYSTEM_FORMALIZE,
               "messages": [{"role": "user", "content": statement[:4000]}]}
    data = transport(payload, key) if transport else default_transport(payload, key, timeout)
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    obj = _extract_json(text)
    out = []
    for p in (obj.get("problems") or [])[:8]:
        cmd = str((p or {}).get("command", "")).strip()
        if cmd:
            out.append({"label": str(p.get("label", ""))[:80], "command": cmd[:400]})
    if not out:
        raise InputError("L'assistant n'a pas su traduire cet énoncé en calculs.")
    return out
