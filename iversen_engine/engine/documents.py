"""
Lecture de documents d'exercices : texte, Word (.docx, ÉQUATIONS ET EXPOSANTS WORD COMPRIS), PDF, images.

- .docx : paragraphes, tableaux, équations de l'éditeur Word (OMML) et texte mis en exposant/indice. python-docx
  ignore les équations : sans lecture spécifique, tout énoncé écrit avec l'éditeur d'équations serait invisible.
- .pdf : texte extrait par pypdf ; un PDF scanné (sans texte) est rendu puis lu par OCR si possible.
- images : OCR page entière (Tesseract côté ordinateur ; ML Kit natif côté téléphone, hors de ce module).
Les modules lourds sont importés à la demande : l'absence de l'un d'eux ne casse jamais le démarrage.
"""
from __future__ import annotations

import io
import os
import re
import tempfile
from pathlib import Path
from typing import Dict, List

from .ocr_fix import fix_ocr_lines
from .pro_common import InputError

MAX_BYTES = 25 * 1024 * 1024
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
_M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


# ------------------------------------------------------------------ Word : équations OMML -> texte linéaire
def _local(el) -> str:
    return el.tag.split("}")[-1] if isinstance(el.tag, str) else ""


def _kids(el, name: str):
    return [c for c in el if _local(c) == name]


def omml_to_text(el) -> str:
    t = _local(el)
    g = lambda n: next(iter(_kids(el, n)), None)
    inner = lambda n: omml_to_text(g(n)) if g(n) is not None else ""
    if t == "t":
        return el.text or ""
    if t == "f":
        return f"({inner('num')})/({inner('den')})"
    if t == "sSup":
        return f"{inner('e')}^({inner('sup')})"
    if t == "sSub":
        return f"{inner('e')}_({inner('sub')})"
    if t == "sSubSup":
        return f"{inner('e')}_({inner('sub')})^({inner('sup')})"
    if t == "rad":
        deg = inner("deg").strip()
        return f"root({inner('e')},{deg})" if deg else f"sqrt({inner('e')})"
    if t == "d":
        pr = g("dPr")
        beg = end = None
        sep = ","
        if pr is not None:
            for c in pr:
                v = c.get(_M + "val")
                if _local(c) == "begChr":
                    beg = v
                elif _local(c) == "endChr":
                    end = v
                elif _local(c) == "sepChr":
                    sep = v or ","
        body = sep.join(omml_to_text(c) for c in _kids(el, "e"))
        return f"{'(' if beg is None else beg}{body}{')' if end is None else end}"
    if t == "nary":
        pr = g("naryPr")
        ch = "∫"
        if pr is not None:
            for c in pr:
                if _local(c) == "chr" and c.get(_M + "val"):
                    ch = c.get(_M + "val")
        sub, sup = inner("sub").strip(), inner("sup").strip()
        return f"{ch}" + (f"_({sub})" if sub else "") + (f"^({sup})" if sup else "") + f" {inner('e')}"
    if t == "func":
        return f"{inner('fName')}({inner('e')})" if inner("fName") not in ("lim",) else f"lim {inner('e')}"
    if t == "limLow":
        return f"{inner('e')} {inner('lim')}"
    if t in ("eqArr",):
        return "; ".join(omml_to_text(c) for c in _kids(el, "e"))
    return "".join(omml_to_text(c) for c in el)


def _run_text(r) -> str:
    out = []
    for ch in r:
        if ch.tag == _W + "t":
            out.append(ch.text or "")
        elif ch.tag in (_W + "tab", _W + "br"):
            out.append(" ")
    txt = "".join(out)
    if not txt.strip():
        return txt
    rpr = next((c for c in r if c.tag == _W + "rPr"), None)
    va = next((c for c in rpr if c.tag == _W + "vertAlign"), None) if rpr is not None else None
    mode = va.get(_W + "val") if va is not None else None
    if mode == "superscript":          # x² saisi en « exposant » dans Word : le texte brut serait « x2 »
        t = txt.strip()
        return "^" + (t if re.fullmatch(r"-?\d|[a-zA-Z]", t) else f"({t})")
    if mode == "subscript":
        return "_(" + txt.strip() + ")"
    return txt


def _paragraph_text(p) -> str:
    out: List[str] = []

    def walk(node):
        for ch in node:
            if ch.tag == _W + "r":
                out.append(_run_text(ch))
            elif ch.tag == _M + "oMath":
                out.append(" " + omml_to_text(ch) + " ")
            elif isinstance(ch.tag, str) and ch.tag in (_W + "hyperlink", _W + "smartTag", _W + "ins", _W + "sdt", _W + "sdtContent", _M + "oMathPara"):
                walk(ch)

    walk(p)
    return re.sub(r"[ \t]+", " ", "".join(out)).strip()


def _docx_lines(data: bytes) -> List[str]:
    try:
        from docx import Document
    except ImportError as e:  # pragma: no cover
        raise InputError("La lecture des fichiers Word n'est pas disponible sur cet appareil.") from e
    try:
        doc = Document(io.BytesIO(data))
    except Exception as e:  # noqa: BLE001
        raise InputError("Ce fichier Word est illisible (fichier corrompu ou format .doc ancien : enregistrez-le en .docx).") from e
    lines: List[str] = []
    for el in doc.element.body.iter():
        if el.tag == _W + "p":
            txt = _paragraph_text(el)
            if txt:
                lines.append(txt)
    return lines


# ------------------------------------------------------------------ PDF
def _pdf_lines(data: bytes) -> Dict:
    try:
        from pypdf import PdfReader
    except ImportError as e:  # pragma: no cover
        raise InputError("La lecture des PDF n'est pas disponible sur cet appareil.") from e
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:  # noqa: BLE001
                raise InputError("Ce PDF est protégé par un mot de passe.")
    except InputError:
        raise
    except Exception as e:  # noqa: BLE001
        raise InputError("Ce PDF est illisible ou corrompu.") from e
    pages = []
    for pg in reader.pages[:60]:
        try:
            pages.append(pg.extract_text() or "")
        except Exception:  # noqa: BLE001
            pages.append("")
    text = "\n".join(pages)
    meaningful = len(re.findall(r"[A-Za-zÀ-ÿ0-9]", text))
    return {"lines": text.splitlines(), "pages": len(reader.pages), "needs_ocr": meaningful < 20 * max(1, len(reader.pages)) // 2}


def _ocr_pdf_pages(data: bytes) -> List[str]:
    """PDF scanné (aucun texte) : rendu des pages puis OCR. Ordinateur uniquement (pypdfium2 + Tesseract)."""
    try:
        import pypdfium2 as pdfium
        from ocr.reader import extract_all_lines
    except ImportError:
        return []
    lines: List[str] = []
    pdf = pdfium.PdfDocument(data)
    for i in range(min(len(pdf), 15)):
        img = pdf[i].render(scale=2.5).to_pil()
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            img.save(tmp.name)
        try:
            lines += extract_all_lines(tmp.name)
        finally:
            os.unlink(tmp.name)
    return lines


# ------------------------------------------------------------------ point d'entrée
def extract_document(filename: str, data: bytes) -> Dict:
    if len(data) > MAX_BYTES:
        raise InputError("Fichier trop volumineux (25 Mo maximum).")
    if not data:
        raise InputError("Fichier vide.")
    ext = Path(filename or "").suffix.lower()
    warnings: List[str] = []
    if ext in (".txt", ".md", ".csv", ".tex", ""):
        text = ""
        for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
            try:
                text = data.decode(enc)
                break
            except UnicodeError:
                continue
        return {"kind": "text", "lines": text.splitlines(), "pages": 1, "needs_ocr": False, "warnings": warnings}
    if ext == ".docx":
        return {"kind": "docx", "lines": _docx_lines(data), "pages": None, "needs_ocr": False, "warnings": warnings}
    if ext == ".pdf":
        r = _pdf_lines(data)
        if r["needs_ocr"]:
            ocr_lines = _ocr_pdf_pages(data)
            if ocr_lines:
                r["lines"], r["needs_ocr"] = fix_ocr_lines(ocr_lines), False
                warnings.append("PDF scanné : texte lu par reconnaissance optique, relisez-le avant de corriger.")
        else:
            warnings.append("Les formules d'un PDF (exposants, fractions) sont parfois mal restituées : relisez l'énoncé avant de corriger.")
        return {"kind": "pdf", **r, "warnings": warnings}
    if ext in IMAGE_EXT:
        try:
            from ocr.reader import OcrUnavailableError, extract_all_lines_checked
        except ImportError as e:  # pragma: no cover
            raise InputError("OCR_UNAVAILABLE") from e
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            tmp.write(data)
        try:
            try:
                lines, suspect = extract_all_lines_checked(tmp.name)
            except OcrUnavailableError as e:
                raise InputError("OCR_UNAVAILABLE") from e
        finally:
            os.unlink(tmp.name)
        warnings.append("Texte lu par reconnaissance optique : relisez les exposants, fractions et racines avant de corriger.")
        fixed = fix_ocr_lines(lines)
        return {"kind": "image", "lines": fixed, "pages": 1, "needs_ocr": False, "warnings": warnings, "suspect": fix_ocr_lines(suspect)}
    if ext in (".doc", ".odt", ".rtf", ".pages"):
        raise InputError(f"Le format « {ext} » n'est pas pris en charge : enregistrez le document en .docx ou en PDF.")
    raise InputError(f"Format de fichier non pris en charge : « {ext} ». Formats acceptés : PDF, Word (.docx), texte, images (png, jpg, webp…).")
