"""
Lecture OCR d'une image d'énoncé — 100% open-source (Tesseract), tourne offline.

Portée honnête de ce module (Phase 2) : Tesseract est un OCR généraliste, PAS un OCR
mathématique spécialisé (type Mathpix). Il lit correctement du texte imprimé sur une
ligne simple ("f(x) = x^3 - 3x + 2"), mais échoue ou fait n'importe quoi sur : les
fractions empilées, les exposants réellement en exposant (vs "^" tapé — confirmé
irrécupérable par simple prétraitement, voir README), les racines carrées avec barre,
l'écriture manuscrite. C'est pourquoi le texte extrait est TOUJOURS présenté à
l'utilisateur pour confirmation/édition avant d'être envoyé au moteur de correction.

Le prétraitement ci-dessous a été mis au point empiriquement sur des photos de cahier
synthétiques dégradées (grille bleue, éclairage inégal, légère rotation, flou léger) :
en isolant chaque facteur de dégradation séparément, l'éclairage inégal s'est révélé
être, de loin, le facteur qui casse le plus l'OCR — d'où l'usage d'un seuillage
ADAPTATIF (qui s'ajuste localement) plutôt qu'un seuil global fixe.

Disponibilité — IMPORTANT (build Android/Chaquopy) : ce module dépend d'OpenCV
(cv2) et de pytesseract, qui a lui-même besoin d'un EXÉCUTABLE natif `tesseract`
installé sur la machine. Ni l'un ni l'autre ne fait partie de la liste
`pip { install(...) }` du build Chaquopy (android/app/build.gradle.kts) — et de
toute façon, `tesseract` en tant que binaire externe appelé en sous-processus
n'est pas quelque chose qu'une app Android sandboxée peut exécuter (voir
android/app/src/main/python/ocr/README.md pour la piste retenue : Google
ML Kit, dont la dépendance Gradle existe déjà mais dont le pont Python↔Java
reste à écrire). cv2/pytesseract étaient donc importés sans filet ici, ce qui
faisait planter l'import de ce module — et donc de tout app.py, qui l'importe
en tête de fichier — au tout premier lancement sur Android : pas seulement
l'OCR qui ne marchait pas, c'est TOUTE l'application qui ne démarrait pas.
On importe donc maintenant ces deux dépendances de façon défensive : le reste
de l'application (fonctions, équations, géométrie, etc., qui n'ont rien à voir
avec l'OCR) continue de fonctionner normalement même si cv2/pytesseract sont
absents ; seules les fonctions OCR elles-mêmes lèvent alors une erreur claire
et récupérable (OcrUnavailableError), au lieu d'empêcher tout le reste de
tourner.
"""
from pathlib import Path
from typing import Union, List, Dict

import re

import numpy as np
from PIL import Image

try:
    import cv2
    import pytesseract
    OCR_AVAILABLE = True
    _IMPORT_ERROR: Exception | None = None
except ImportError as _e:  # pragma: no cover - exercé uniquement quand cv2/pytesseract manquent
    cv2 = None  # type: ignore[assignment]
    pytesseract = None  # type: ignore[assignment]
    OCR_AVAILABLE = False
    _IMPORT_ERROR = _e


class OcrUnavailableError(RuntimeError):
    """La lecture OCR n'est pas disponible sur cette plateforme/ce build (ex:
    build Android où cv2/pytesseract ne sont pas embarqués). Distincte d'une
    erreur de lecture d'image : ici, ce n'est pas la photo qui pose problème,
    c'est la fonctionnalité elle-même qui est absente de ce build."""


def _require_ocr() -> None:
    if not OCR_AVAILABLE:
        raise OcrUnavailableError(
            "La lecture OCR n'est pas disponible dans ce build (dépendances "
            f"cv2/pytesseract absentes : {_IMPORT_ERROR}). Sur mobile, saisissez "
            "l'expression directement au clavier en attendant l'intégration "
            "d'un OCR natif (voir ocr/README.md)."
        )


def _remove_grid_lines(rgb: np.ndarray) -> np.ndarray:
    """Supprime les lignes de grille bleu clair typiques d'un papier de cahier
    (quadrillé/Seyès), en repérant les pixels nettement bleutés et clairs, et en
    les remplaçant par du blanc. Le texte (sombre, tous canaux bas) n'est pas
    affecté même s'il contient un peu de bleu."""
    r, g, b = rgb[:, :, 0].astype(int), rgb[:, :, 1].astype(int), rgb[:, :, 2].astype(int)
    min_channel = np.minimum(np.minimum(r, g), b)
    grid_mask = (b - r > 12) & (min_channel > 140)
    cleaned = rgb.copy()
    cleaned[grid_mask] = [255, 255, 255]
    return cleaned


def _deskew(gray: np.ndarray) -> np.ndarray:
    """Corrige une légère rotation (photo prise à main levée) en détectant
    l'orientation du texte via le rectangle englobant minimal des pixels d'encre."""
    inv = 255 - gray
    _, thresh = cv2.threshold(inv, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(thresh > 0))
    if len(coords) < 20:
        return gray  # pas assez de contenu détecté pour estimer un angle fiable
    angle = cv2.minAreaRect(coords)[-1]
    angle = -(90 + angle) if angle < -45 else -angle
    if abs(angle) < 0.3:
        return gray  # rotation négligeable, inutile de ré-échantillonner l'image
    h, w = gray.shape
    matrix = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
    return cv2.warpAffine(gray, matrix, (w, h), flags=cv2.INTER_CUBIC,
                           borderMode=cv2.BORDER_CONSTANT, borderValue=255)


def _preprocess(image: Image.Image) -> Image.Image:
    """Pipeline complet : agrandissement, suppression de grille, redressement,
    puis seuillage ADAPTATIF (robuste à un éclairage inégal, contrairement à un
    seuil global fixe — voir docstring du module pour la justification empirique)."""
    rgb = np.array(image.convert("RGB"))

    h, w = rgb.shape[:2]
    if w < 900:
        ratio = 900 / w
        rgb = cv2.resize(rgb, (int(w * ratio), int(h * ratio)), interpolation=cv2.INTER_LANCZOS4)

    rgb = _remove_grid_lines(rgb)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    gray = _deskew(gray)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)

    binary = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY,
        blockSize=41, C=15,
    )
    return Image.fromarray(binary)


def extract_text(image_path: Union[str, Path], single_line: bool = True) -> str:
    """Extrait le texte brut d'une image. `single_line=True` optimise pour un
    énoncé tenant sur une ligne (le cas d'usage principal de cette Phase 2) ;
    passer False pour un bloc de texte multi-lignes (énoncé complet)."""
    _require_ocr()
    image = Image.open(image_path)
    processed = _preprocess(image)
    psm = 7 if single_line else 6  # 7 = ligne unique, 6 = bloc uniforme
    config = f"--psm {psm}"
    text = pytesseract.image_to_string(processed, config=config)
    return text.strip()


_MATH_CHARS = set("0123456789xXyYfFgGhH()+-*/=^.,√π")


def _math_likelihood(text: str) -> float:
    """Score heuristique (0 à 1) de la probabilité qu'une ligne de texte OCR soit
    une expression mathématique plutôt qu'une phrase de consigne ou du bruit :
    proportion de caractères "typiques d'une formule" + bonus pour un signe '='."""
    stripped = text.strip()
    if not stripped:
        return 0.0
    relevant = sum(1 for c in stripped if c in _MATH_CHARS)
    score = relevant / len(stripped)
    if "=" in stripped:
        score += 0.15
    if any(c.isdigit() for c in stripped):
        score += 0.1
    # une ligne très longue et bavarde ("Soit f la fonction définie par...") est
    # probablement une consigne, pas l'expression elle-même : léger malus
    if len(stripped) > 60:
        score -= 0.15
    return max(0.0, min(1.0, score))


def extract_line_candidates(image_path: Union[str, Path], max_candidates: int = 5) -> List[Dict]:
    """Pour une photo pleine page (énoncé pas pré-recadré sur une seule ligne) :
    détecte les lignes de texte via les boîtes englobantes de Tesseract, et les
    classe par vraisemblance d'être une expression mathématique. Ne choisit
    JAMAIS automatiquement à la place de l'utilisateur — renvoie les meilleurs
    candidats pour confirmation, comme le reste du pipeline OCR de ce projet."""
    _require_ocr()
    image = Image.open(image_path)
    processed = _preprocess(image)
    data = pytesseract.image_to_data(processed, config="--psm 6", output_type=pytesseract.Output.DICT)

    lines: Dict[tuple, List[str]] = {}
    boxes: Dict[tuple, List[int]] = {}
    n = len(data["text"])
    for i in range(n):
        word = data["text"][i].strip()
        if not word:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(key, []).append(word)
        x0, y0, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
        if key not in boxes:
            boxes[key] = [x0, y0, x0 + w, y0 + h]
        else:
            b = boxes[key]
            boxes[key] = [min(b[0], x0), min(b[1], y0), max(b[2], x0 + w), max(b[3], y0 + h)]

    candidates = []
    for key, words in lines.items():
        text = " ".join(words)
        candidates.append({
            "text": text,
            "score": round(_math_likelihood(text), 3),
            "bbox": boxes[key],
        })

    candidates.sort(key=lambda c: c["score"], reverse=True)
    return candidates[:max_candidates]


def _ocr_langs() -> str:
    """fra+eng si le modèle français est installé, sinon eng (les formules sont de toute façon quasi ASCII)."""
    try:
        langs = set(pytesseract.get_languages(config=""))
    except Exception:  # noqa: BLE001
        return "eng"
    return "fra+eng" if {"fra", "eng"} <= langs else "eng"


def _avg_conf(data: dict) -> float:
    confs = [float(c) for c, t in zip(data["conf"], data["text"]) if str(t).strip() and float(c) >= 0]
    return sum(confs) / len(confs) if confs else 0.0


def _projection_angle(binary: np.ndarray) -> float:
    """Angle de rotation (±8°) qui rend les lignes de texte horizontales : on maximise la variance du profil de
    projection des lignes (méthode robuste au bruit et aux ombres, contrairement à minAreaRect)."""
    h, w = binary.shape
    sc = 700.0 / max(h, w)
    small = cv2.resize(binary, (max(int(w * sc), 1), max(int(h * sc), 1)), interpolation=cv2.INTER_AREA) if sc < 1 else binary
    sh, sw = small.shape
    best, best_a = -1.0, 0.0
    for a in np.arange(-8.0, 8.01, 0.5):
        m = cv2.getRotationMatrix2D((sw / 2, sh / 2), a, 1.0)
        r = cv2.warpAffine(small, m, (sw, sh), flags=cv2.INTER_LINEAR, borderValue=0)
        v = float(np.var(r.sum(axis=1)))
        if v > best:
            best, best_a = v, float(a)
    # affinage autour du meilleur angle
    for a in np.arange(best_a - 0.4, best_a + 0.41, 0.1):
        m = cv2.getRotationMatrix2D((sw / 2, sh / 2), a, 1.0)
        r = cv2.warpAffine(small, m, (sw, sh), flags=cv2.INTER_LINEAR, borderValue=0)
        v = float(np.var(r.sum(axis=1)))
        if v > best:
            best, best_a = v, float(a)
    return best_a


def _robust_variants(image: Image.Image) -> list:
    """Photos réelles (ombres, grain, flou léger, page penchée) : normalisation du fond, débruitage, redressement par
    projection, mise à l'échelle, puis deux sorties (niveaux de gris normalisés et binaire)."""
    rgb = np.array(image.convert("RGB"))
    rgb = _remove_grid_lines(rgb)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    h, w = gray.shape
    k = max(31, (min(h, w) // 15) | 1)
    bg = cv2.medianBlur(cv2.dilate(gray, np.ones((7, 7), np.uint8)), k if k % 2 else k + 1)
    norm = cv2.divide(gray, bg, scale=255)
    norm = cv2.fastNlMeansDenoising(norm, None, h=12, templateWindowSize=7, searchWindowSize=21)
    _, ink = cv2.threshold(255 - norm, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    angle = _projection_angle(ink)
    if abs(angle) >= 0.2:
        m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
        norm = cv2.warpAffine(norm, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=255)
    if w < 1600 or w > 2800:
        r = 2000.0 / w
        norm = cv2.resize(norm, (int(w * r), int(h * r)), interpolation=cv2.INTER_CUBIC if r > 1 else cv2.INTER_AREA)
    _, binary = cv2.threshold(norm, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    return [("robuste-gris", Image.fromarray(norm)), ("robuste-binaire", Image.fromarray(binary))]


def extract_document(image_path: Union[str, Path]) -> Dict:
    """Lecture d'une page ENTIÈRE (plusieurs exercices) : retourne le texte multi-lignes dans l'ordre de lecture.

    Deux prétraitements sont essayés (binarisation adaptative et niveaux de gris simples) et celui dont la
    confiance Tesseract moyenne est la meilleure est conservé ; le texte passe ensuite par `math_fix`.
    Le texte est TOUJOURS renvoyé pour relecture : l'OCR généraliste ne lit pas les fractions empilées
    ni les exposants réellement en exposant."""
    from .math_fix import fix_text
    _require_ocr()
    image = Image.open(image_path)
    image.load()
    langs = _ocr_langs()
    def _read(image):
        nfrac = 0
        try:
            from .fractions import flatten_fractions, merge_words
            image, found = flatten_fractions(image, "eng")      # fractions empilées -> repères « ZQk »
            nfrac = len(found)
        except Exception:  # noqa: BLE001
            nfrac, found = 0, []
        variants = []
        if not found:
            try:
                variants.append(("adaptatif", _preprocess(image)))
            except Exception:  # noqa: BLE001
                pass
        g = image.convert("L")
        scale = 1.0
        if g.width < 1200:
            scale = 1200 / g.width
            g = g.resize((1200, int(g.height * scale)), Image.LANCZOS)
        variants.append(("gris", g))
        best_text, best_conf, best_name = "", -1.0, ""
        for name, img in variants:
            sc = scale if name == "gris" else 1.0
            for psm in (6, 4):
                try:
                    data = pytesseract.image_to_data(img, lang=langs, config=f"--psm {psm}", output_type=pytesseract.Output.DICT)
                except Exception:  # noqa: BLE001
                    continue
                words = merge_words(data, found, sc) if found else [(data["block_num"][i], data["par_num"][i], data["line_num"][i], data["text"][i]) for i in range(len(data["text"])) if str(data["text"][i]).strip()]
                lines: Dict[tuple, List[str]] = {}
                for b_, p_, l, w in words:
                    lines.setdefault((b_, p_, l), []).append(w)
                text = "\n".join(" ".join(v) for v in lines.values())
                conf = _avg_conf(data) * (1 + min(len(text), 400) / 4000)
                if conf > best_conf and text.strip():
                    best_text, best_conf, best_name = text, conf, f"{name}/psm{psm}"
        return best_text, best_conf, best_name, nfrac

    sources = []
    try:                                     # photo : fond normalisé, débruitée, redressée (les fractions sont cherchées sur CETTE image)
        sources.append(("", _robust_variants(image)[0][1].convert("RGB")))
    except Exception:  # noqa: BLE001
        pass
    sources.append(("", image))
    best_text, best_conf, best_name, nfrac = "", -1.0, "", 0
    for k, (_, src) in enumerate(sources):
        t, c, n, nf = _read(src)
        if c > best_conf:
            best_text, best_conf, best_name, nfrac = t, c, ("photo/" if k == 0 and len(sources) > 1 else "") + n, nf
        if best_conf >= 60:                  # lecture nette : inutile d'essayer l'image brute
            break
    best_text = re.sub(r"\bX\b", "x", best_text)
    best_text = re.sub(r"(?<=[\d)])X\b", "x", best_text)
    best_text = re.sub(r"\b([fF])[XK]\)", "f(x)", best_text)
    best_text = re.sub(r"\b([FGH])(?=\s*\(\s*x\s*\))", lambda m: m.group(1).lower(), best_text)
    return {"text": fix_text(best_text), "raw": best_text, "confidence": round(max(best_conf, 0.0), 1), "variant": best_name, "lang": langs, "fractions": nfrac}
def _norm_cmp(t: str) -> str:
    t = t.lower().replace("−", "-").replace("–", "-").replace("—", "-").replace("·", "*").replace("×", "*").replace("÷", "/")
    t = re.sub(r"^\s*(?:\d{1,2}|[a-z])\s*[).]\s*", "", t)               # numérotation « 2) »
    t = re.sub(r"\*\*", "^", t)
    return re.sub(r"[^0-9a-zà-ÿ=+<>^/*()\[\]\-]", "", t)


def _second_opinion(image: Image.Image) -> List[str]:
    """Deuxième lecture INDÉPENDANTE (autre prétraitement binaire, autre segmentation de page) : sert à repérer les lignes sur lesquelles
    deux lectures divergent, donc potentiellement fausses (exposant perdu, signe lu de travers)."""
    try:
        vs = dict(_robust_variants(image))
        out = []
        for name, psm in (("robuste-binaire", 4), ("robuste-gris", 11)):
            txt = pytesseract.image_to_string(vs[name], lang=_ocr_langs(), config=f"--psm {psm}")
            out.extend(l for l in txt.splitlines() if l.strip())
        from .math_fix import fix_text as _ft
        return [_ft(l) for l in out]
    except Exception:  # noqa: BLE001
        return []


def diverging_lines(lines: List[str], other: List[str]) -> List[str]:
    """Lignes de `lines` qu'aucune ligne de `other` ne confirme (similarité < 0,9) : lectures à vérifier."""
    import difflib
    alt = [_norm_cmp(l) for l in other if l.strip()]
    if not alt:
        return []
    bad = []
    for l in lines:
        n = _norm_cmp(l)
        if len(n) < 4:
            continue
        if max(difflib.SequenceMatcher(None, n, a).ratio() for a in alt) < 0.97:
            bad.append(l)
    return bad


def suspect_lines(lines: List[str], image: Image.Image) -> List[str]:
    return diverging_lines(lines, _second_opinion(image))


def extract_all_lines_checked(image_path: Union[str, Path]):
    """(lignes, lignes_suspectes) : comme `extract_all_lines`, avec le repérage des lectures incertaines."""
    lines = extract_all_lines(image_path)
    try:
        img = Image.open(image_path)
        img.load()
        return lines, suspect_lines(lines, img)
    except Exception:  # noqa: BLE001
        return lines, []


def extract_all_lines(image_path: Union[str, Path]) -> List[str]:
    """Toutes les lignes de texte d'une page, dans l'ORDRE DE LECTURE (haut -> bas, puis gauche -> droite).
    Sert à lire une feuille entière (série d'exercices) : contrairement à `extract_line_candidates`, rien
    n'est filtré ni limité à quelques candidats.
    Passe d'abord par `extract_document` (fractions empilées, racines, exposants, corrections de symboles)."""
    _require_ocr()
    try:
        txt = extract_document(image_path)["text"]
        got = [l.strip() for l in txt.splitlines() if l.strip()]
        if got:
            return got
    except OcrUnavailableError:
        raise
    except Exception:  # noqa: BLE001
        pass
    image = Image.open(image_path)
    processed = _preprocess(image)
    data = pytesseract.image_to_data(processed, config="--psm 6", output_type=pytesseract.Output.DICT)
    lines: Dict[tuple, List[str]] = {}
    tops: Dict[tuple, int] = {}
    lefts: Dict[tuple, int] = {}
    for i in range(len(data["text"])):
        word = data["text"][i].strip()
        if not word:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(key, []).append(word)
        tops[key] = min(tops.get(key, 10**9), data["top"][i])
        lefts[key] = min(lefts.get(key, 10**9), data["left"][i])
    order = sorted(lines, key=lambda k: (round(tops[k] / 12), lefts[k]))
    return [" ".join(lines[k]) for k in order]
