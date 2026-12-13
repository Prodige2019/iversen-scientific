"""Mise à plat des écritures « en 2D » : fractions empilées (même imbriquées), racines carrées dessinées, exposants.

Tesseract lit ligne par ligne : une fraction empilée devient trois lignes sans lien, un exposant devient un chiffre
posé à côté, une racine devient un « v ». On repère donc ces structures dans l'image, on lit leurs morceaux
séparément (récursivement : une fraction peut contenir une fraction, une racine, un exposant), puis on REMPLACE
chaque bloc dans l'image par le texte linéaire correspondant — « (num)/(den) », « sqrt(…) », « ^2 » — écrit sur la
ligne (le reste de la ligne est décalé vers la droite). Après la lecture de la page, `merge_words` remplace les
mots tombés dans ces blocs par le texte exact lu à part : on ne relit jamais du texte redessiné.
"""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

_REG = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf",
        "/Library/Fonts/Arial.ttf", "C:/Windows/Fonts/arial.ttf", "arial.ttf"]
MAX_DEPTH = 3
MAX_JOBS = 60


def _font(size: int):
    for f in _REG:
        try:
            return ImageFont.truetype(f, size)
        except Exception:  # noqa: BLE001
            continue
    try:
        return ImageFont.load_default(size)
    except Exception:  # noqa: BLE001
        return None


def _ink(gray: np.ndarray) -> np.ndarray:
    import cv2
    _, b = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return b


def _clean(t: str) -> str:
    t = t.strip().replace("—", "-").replace("–", "-").replace("−", "-").replace("×", "*").replace("|", "1")
    t = "".join(t.split())
    if re.fullmatch(r"([A-Za-z])\1", t, re.I):                       # « Xx » lu pour un « x » isolé
        t = t[0]
    t = re.sub(r"(?<![A-Za-z0-9])l(?![A-Za-z0-9])", "1", t)
    t = re.sub(r"(?<=[-+*/^(])l(?=[)+\-*/^]|$)|(?<=[0-9])l(?![a-z])|(?<=[-+*/^(])[oO](?=[)+\-*/^]|$)", lambda m: "1" if m.group(0) in "lL" else "0", t)
    t = re.sub(r"\bX\b|(?<=[\d)(+\-*/^])X(?![A-Za-z])", "x", t)
    return t


# --------------------------------------------------------------------------------------------- lecture d'un morceau
def _read_region(gray: np.ndarray, box: Tuple[int, int, int, int], lang: str, depth: int) -> str:
    import pytesseract
    x0, y0, x1, y1 = box
    crop = gray[max(y0 - 3, 0):y1 + 4, max(x0 - 3, 0):x1 + 4]
    if crop.size == 0 or crop.shape[0] < 4 or crop.shape[1] < 3:
        return ""
    sub, found = (crop, [])
    if depth < MAX_DEPTH:
        sub, found = _flatten_array(crop, lang, depth + 1)
    img = Image.fromarray(sub)
    scale = max(1.0, 48 / max(img.height, 1))
    if scale > 1:
        img = img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)
    pad = Image.new("L", (img.width + 40, img.height + 40), 255)
    pad.paste(img, (20, 20))
    psm = 7
    if found:
        data = pytesseract.image_to_data(pad, lang=lang, config="--psm 7", output_type=pytesseract.Output.DICT)
        words = merge_words(_shift(data, 20, 20), found, scale)
        return _clean("".join(w[3] for w in words))
    return _clean(pytesseract.image_to_string(pad, lang=lang, config=f"--psm {psm}"))


def _shift(data: dict, dx: int, dy: int) -> dict:
    d = dict(data)
    d["left"] = [v - dx for v in data["left"]]
    d["top"] = [v - dy for v in data["top"]]
    return d


# --------------------------------------------------------------------------------------------- détection
def _components(ink: np.ndarray):
    import cv2
    n, lab, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    comps = []
    for i in range(1, n):
        x, y, w, h, a = (int(v) for v in stats[i])
        if a >= 3:
            comps.append({"i": i, "x": x, "y": y, "w": w, "h": h, "a": a})
    return lab, comps


def _line_height(comps, hmax) -> float:
    hs = [c["h"] for c in comps if 6 <= c["h"] <= hmax and c["w"] <= hmax]
    return float(np.median(hs)) if hs else 20.0


def _region_bbox(ink: np.ndarray, x: int, w: int, y_from: int, y_to: int, H: float, up: bool):
    ys = range(y_from, y_to, -1) if up else range(y_from, y_to)
    first = last = None
    gap = 0
    for yy in ys:
        row = ink[yy, max(x - 2, 0):x + w + 2]
        if row.any():
            if first is None:
                if abs(yy - y_from) > 1.6 * H:
                    return None
                first = yy
            last = yy
            gap = 0
        elif first is not None:
            gap += 1
            if gap > 0.45 * H:
                break
    if first is None:
        return None
    ya, yb = (last, first) if up else (first, last)
    cols = np.where(ink[ya:yb + 1, max(x - 2, 0):x + w + 2].any(axis=0))[0]
    if cols.size == 0:
        return None
    return max(x - 2, 0) + int(cols.min()), ya, max(x - 2, 0) + int(cols.max()), yb


def _fraction_jobs(ink, comps, H):
    jobs = []
    for c in comps:
        x, y, bw, bh = c["x"], c["y"], c["w"], c["h"]
        if not (bw >= max(1.0 * H, 20) and bh <= max(0.25 * H, 4) and c["a"] >= 0.6 * bw * bh):
            continue
        num = _region_bbox(ink, x, bw, y - 1, max(y - int(4 * H), 0), H, True)
        den = _region_bbox(ink, x, bw, y + bh, min(y + bh + int(4 * H), ink.shape[0] - 1), H, False)
        if not num or not den:
            continue
        if (num[3] - num[1]) < 0.4 * H or (den[3] - den[1]) < 0.4 * H:
            continue                                                  # « = » : deux traits, pas de numérateur
        # le numérateur / dénominateur est de l'ordre de la barre (sinon : titre, tableau, soulignement…)
        if (num[2] - num[0]) > 1.5 * bw or (den[2] - den[0]) > 1.5 * bw:
            continue
        box = (min(num[0], den[0], x) - 2, num[1] - 2, max(num[2], den[2], x + bw) + 2, den[3] + 2)
        jobs.append({"kind": "frac", "box": box, "cy": y + bh // 2, "parts": [num, den]})
    return jobs


def _root_jobs(ink, lab, comps, H):
    jobs = []
    for c in comps:
        x, y, w, h = c["x"], c["y"], c["w"], c["h"]
        if w < 1.2 * H or h < 0.8 * H or h > 4 * H or c["a"] < 0.1 * w * h * 0.0 + 8:
            continue
        mask = (lab[y:y + h, x:x + w] == c["i"])
        top_rows = mask[:max(3, int(0.12 * h))]
        best = 0
        for r in top_rows:
            run = cur = 0
            for v in r:
                cur = cur + 1 if v else 0
                run = max(run, cur)
            best = max(best, run)
        if best < max(1.0 * H, 0.6 * w):
            continue
        # la barre du haut doit surplomber une zone d'encre (le radicande) et rien ne doit être juste au-dessus
        rx0 = x + int(0.45 * H)
        sub = ink[y + 3:y + h, rx0:x + w].copy()
        sub[(lab[y + 3:y + h, rx0:x + w] == c["i"])] = 0
        if not sub.any():
            continue
        ys, xs = np.where(sub)
        rad = (rx0 + int(xs.min()), y + 3 + int(ys.min()), rx0 + int(xs.max()), y + 3 + int(ys.max()))
        box = [x - 1, y - 1, max(x + w, rad[2]) + 1, max(y + h, rad[3]) + 1]
        index_box = None
        # indice de racine (cubique…) : petit signe à gauche, au-dessus du milieu du radical
        for d in comps:
            if d is c or d["x"] + d["w"] > x + 0.3 * H or d["x"] + d["w"] < x - 0.9 * H:
                continue
            if d["h"] <= 0.7 * H and d["y"] + d["h"] <= y + 0.42 * h and d["y"] >= y - 0.4 * H and d["x"] + d["w"] >= x - 0.5 * H:
                index_box = (d["x"], d["y"], d["x"] + d["w"], d["y"] + d["h"])
                box[0] = min(box[0], d["x"] - 1)
        jobs.append({"kind": "root", "box": tuple(box), "cy": (rad[1] + rad[3]) // 2, "parts": [rad], "index": index_box, "skip": {c["i"]}})
    return jobs


def _exponent_jobs(comps, H, taken):
    jobs = []
    cs = sorted((c for c in comps if c["i"] not in taken), key=lambda c: c["x"])
    used = set()
    for b in cs:
        if b["h"] < 0.45 * H or b["i"] in used:
            continue
        # candidats : petits signes juste à droite, plus hauts que le milieu de la base
        grp = []
        for s in cs:
            if s["i"] == b["i"] or s["i"] in used:
                continue
            if s["x"] < b["x"] + b["w"] - 0.15 * H or s["x"] > b["x"] + b["w"] + 0.5 * H:
                continue
            small = 0.4 * H <= s["h"] <= 0.85 * H and s["w"] >= 0.2 * H
            raised = (s["y"] + s["h"]) <= b["y"] + 0.72 * b["h"] and (s["y"] + s["h"] / 2) < (b["y"] + b["h"] / 2) - 0.1 * H
            if small and raised:
                grp = [s]
                break
        if not grp:
            continue
        top, bot = grp[0]["y"], grp[0]["y"] + grp[0]["h"]
        right = grp[0]["x"] + grp[0]["w"]
        for s in cs:                                                 # signes suivants de l'exposant (« 10 », « -1 », « n+1 »)
            if s["i"] == grp[0]["i"] or s["i"] in used or s["x"] < right - 2:
                continue
            if s["x"] - right > 0.35 * H:
                continue
            cy = s["y"] + s["h"] / 2
            if top - 0.15 * H <= cy <= bot + 0.15 * H and s["h"] <= 0.8 * H:
                grp.append(s)
                right = max(right, s["x"] + s["w"])
                top, bot = min(top, s["y"]), max(bot, s["y"] + s["h"])
        for s in grp:
            used.add(s["i"])
        sb = (min(s["x"] for s in grp), top, max(s["x"] + s["w"] for s in grp), bot)
        jobs.append({"kind": "exp", "box": sb, "cy": (b["y"] + b["h"] // 2), "base": b, "parts": [sb], "band": (min(b["y"], top) - 2, max(b["y"] + b["h"], bot) + 2),
                     "skip": {s["i"] for s in grp}})
    return jobs


def _inside(a, b) -> bool:
    return a[0] >= b[0] - 1 and a[1] >= b[1] - 1 and a[2] <= b[2] + 1 and a[3] <= b[3] + 1


# --------------------------------------------------------------------------------------------- mise à plat
def _flatten_array(gray: np.ndarray, lang: str, depth: int = 0) -> Tuple[np.ndarray, list]:
    try:
        import cv2  # noqa: F401
    except Exception:  # noqa: BLE001
        return gray, []
    if gray.shape[0] < 8 or gray.shape[1] < 8:
        return gray, []
    ink = _ink(gray)
    lab, comps = _components(ink)
    if not comps:
        return gray, []
    H = _line_height(comps, gray.shape[0] // 3)
    jobs = _fraction_jobs(ink, comps, H) + _root_jobs(ink, lab, comps, H)
    taken = set().union(*[j.get("skip", set()) for j in jobs]) if jobs else set()
    # composantes appartenant à une fraction / une racine : ne pas les traiter comme base ou exposant
    inner = [j["box"] for j in jobs]
    free = [c for c in comps if not any(_inside((c["x"], c["y"], c["x"] + c["w"], c["y"] + c["h"]), b) for b in inner)]
    jobs += _exponent_jobs(free, H, taken)
    # on ne garde que les blocs « extérieurs » : le contenu des autres est lu par récursion
    outer = [j for j in jobs if not any(o is not j and o["kind"] in ("frac", "root") and _inside(j["box"], o["box"]) for o in jobs)]
    outer.sort(key=lambda j: -j["box"][0])
    outer = outer[:MAX_JOBS]
    if not outer:
        return gray, []
    canvas = gray.copy()
    found: list = []
    size = max(int(H / 0.72), 12)
    font = _font(size)
    if font is None:
        return gray, []
    measure = ImageDraw.Draw(Image.new("L", (1, 1)))
    for j in outer:
        k = j["kind"]
        if k == "frac":
            a, b = (_read_region(gray, j["parts"][0], lang, depth), _read_region(gray, j["parts"][1], lang, depth))
            if not a or not b:
                continue
            text = f"({a})/({b})"
        elif k == "root":
            r = _read_region(gray, j["parts"][0], lang, depth)
            if not r:
                continue
            if j.get("index"):
                n = _read_region(gray, j["index"], lang, depth)
                if not re.fullmatch(r"\d{1,2}", n or ""):
                    continue
                text = f"({r})^(1/{n})"
            else:
                text = f"sqrt({r})"
        else:
            e = _read_region(gray, j["parts"][0], lang, depth)
            if not e or e in ("0", "o", "O", "°") or not re.fullmatch(r"(?:[0-9]{1,3}|[a-z]|-?[0-9]|[a-z][+\-][0-9a-z]|\([0-9a-z+\-*/]{1,6}\))", e):
                continue                                              # apostrophe, degré, bruit : pas un exposant
            text = f"^{e}" if len(e) == 1 or e.isalnum() else f"^({e})"
        bx0, y0, bx1, y1 = j["box"]
        if k == "exp":
            y0, y1 = j["band"]
        y0, y1 = max(y0, 0), min(y1, canvas.shape[0] - 1)
        bx0, bx1 = max(bx0, 0), min(bx1, canvas.shape[1] - 1)
        tw = int(measure.textlength(text, font=font)) + 40
        dx = tw - (bx1 - bx0 + 1)
        bandh = y1 - y0 + 1
        out = np.full((canvas.shape[0], canvas.shape[1] + max(dx, 0)), 255, dtype=np.uint8)
        out[:, :canvas.shape[1]] = canvas
        piece = Image.new("L", (tw, bandh), 255)
        d = ImageDraw.Draw(piece)
        cy = min(max(j["cy"] - y0, 0), bandh - 1)
        bb = d.textbbox((0, 0), text, font=font)
        d.text((20, cy - (bb[1] + bb[3]) // 2), text, font=font, fill=0)
        right = canvas[y0:y1 + 1, bx1 + 1:]
        out[y0:y1 + 1, :] = 255
        out[y0:y1 + 1, :bx0] = canvas[y0:y1 + 1, :bx0]
        out[y0:y1 + 1, bx0:bx0 + tw] = np.array(piece)
        out[y0:y1 + 1, bx0 + tw:bx0 + tw + right.shape[1]] = right
        canvas = out
        for f_ in found:
            bx = f_["box"]
            if bx and not (bx[3] < y0 or bx[1] > y1) and bx[0] > bx1:
                f_["box"] = [bx[0] + dx, bx[1], bx[2] + dx, bx[3]]
        found.append({"text": text, "box": [bx0 + 14, y0, bx0 + tw - 14, y1], "kind": k})
    return (canvas, found) if found else (gray, [])


def flatten_fractions(image: Image.Image, lang: str = "eng") -> Tuple[Image.Image, list]:
    """Retourne (image aplatie, structures converties). Sans structure 2D : image inchangée."""
    gray = np.array(image.convert("L"))
    if gray.shape[1] < 900:
        s = 900 / gray.shape[1]
        gray = np.array(Image.fromarray(gray).resize((900, int(gray.shape[0] * s)), Image.LANCZOS))
    flat, found = _flatten_array(gray, lang, 0)
    return (Image.fromarray(flat), found) if found else (image, [])


def merge_words(data: dict, found: list, scale: float = 1.0) -> list:
    """Remplace les mots Tesseract situés dans la boîte d'une structure par le texte lu à part.
    Retourne [(bloc, paragraphe, ligne, texte)] dans l'ordre de lecture."""
    out, emitted = [], set()
    for i in range(len(data["text"])):
        w = str(data["text"][i])
        if not w.strip():
            continue
        cx = (data["left"][i] + data["width"][i] / 2) / scale
        cy = (data["top"][i] + data["height"][i] / 2) / scale
        hit = None
        for k, f_ in enumerate(found):
            bx = f_["box"]
            if bx and bx[0] - 3 <= cx <= bx[2] + 3 and bx[1] - 3 <= cy <= bx[3] + 3:
                hit = k
                break
        if hit is None:
            out.append((data["block_num"][i], data["par_num"][i], data["line_num"][i], w))
        elif hit not in emitted:
            emitted.add(hit)
            out.append((data["block_num"][i], data["par_num"][i], data["line_num"][i], found[hit]["text"]))
    return out
