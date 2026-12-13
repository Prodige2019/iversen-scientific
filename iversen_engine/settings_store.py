"""
Réglages locaux (clé du mode en ligne, préférences) + choix du dossier de données.

Le dossier de données est choisi dans cet ordre :
1. variable d'environnement IVERSEN_DATA_DIR (l'app Android la renseigne vers son
   dossier privé, seul endroit garanti en écriture sur téléphone) ;
2. <dossier de l'application>/data (comportement historique, bureau) ;
3. ~/.iversen, puis le dossier temporaire en dernier recours.
La clé n'est jamais renvoyée par l'API : seul son état (présente / absente) l'est.
"""
import json
import os
import tempfile
from pathlib import Path
from typing import Optional

_cached: Optional[Path] = None


def _writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_test"
        probe.write_text("ok")
        probe.unlink()
        return True
    except OSError:
        return False


def data_dir() -> Path:
    global _cached
    if _cached is not None:
        return _cached
    candidates = []
    if os.environ.get("IVERSEN_DATA_DIR"):
        candidates.append(Path(os.environ["IVERSEN_DATA_DIR"]))
    candidates += [Path(__file__).parent / "data", Path.home() / ".iversen", Path(tempfile.gettempdir()) / "iversen"]
    for c in candidates:
        if _writable(c):
            _cached = c
            return c
    _cached = candidates[-1]
    return _cached


def _file() -> Path:
    return data_dir() / "settings.json"


def load() -> dict:
    try:
        return json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save(values: dict) -> None:
    cur = load()
    cur.update(values)
    _file().write_text(json.dumps(cur), encoding="utf-8")
    try:
        os.chmod(_file(), 0o600)
    except OSError:
        pass


def get_online_key() -> Optional[str]:
    """Clé du mode en ligne. Variables d'environnement acceptées : IVERSEN_ONLINE_KEY, GEMINI_API_KEY / GOOGLE_API_KEY
    (gratuit), GROQ_API_KEY (gratuit), ANTHROPIC_API_KEY ; sinon la clé enregistrée dans les réglages."""
    for name in ("IVERSEN_ONLINE_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "GROQ_API_KEY", "ANTHROPIC_API_KEY"):
        if os.environ.get(name):
            return os.environ[name]
    return load().get("online_key") or None


def get_online_config() -> dict:
    """{"provider": "auto|gemini|groq|openai|anthropic", "model": str, "base_url": str} (les trois facultatifs)."""
    cur = load()
    return {"provider": cur.get("online_provider") or "auto", "model": cur.get("online_model") or "",
            "base_url": cur.get("online_base_url") or ""}


def set_online_config(provider: str = "auto", model: str = "", base_url: str = "") -> None:
    save({"online_provider": provider, "online_model": model.strip(), "online_base_url": base_url.strip()})


def set_online_key(key: str) -> None:
    save({"online_key": key.strip()})


def clear_online_key() -> None:
    cur = load()
    cur.pop("online_key", None)
    _file().write_text(json.dumps(cur), encoding="utf-8")
