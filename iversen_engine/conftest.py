"""Configuration pytest : ignore proprement les tests qui exigent Tesseract/OpenCV là où ils sont absents
(ex. environnement identique à l'APK Android, où la lecture de photo est faite par Google ML Kit)."""
import importlib.util

import pytest

_OCR_OK = all(importlib.util.find_spec(m) is not None for m in ("cv2", "pytesseract"))
# Tests qui lisent réellement une image (Tesseract + OpenCV). Les autres tests « ocr » (nettoyage de
# texte, normalisation) fonctionnent partout et restent exécutés, y compris dans l'environnement APK.
_NEEDS_TESSERACT = {
    "test_ocr_pipeline_on_synthetic_image", "test_ocr_page_mode_ranks_the_exercise_line_first",
    "test_api_ocr_endpoint_smoke", "test_api_ocr_rejects_unreadable_image_cleanly",
    "test_api_ocr_page_endpoint_smoke", "test_ocr_page_mode_survives_realistic_notebook_photo",
    "test_api_ocr_endpoints_smoke_test",
}


def pytest_collection_modifyitems(config, items):
    if _OCR_OK:
        return
    skip = pytest.mark.skip(reason="OpenCV/Tesseract absents (cas de l'APK : OCR natif ML Kit) ")
    for item in items:
        if item.name in _NEEDS_TESSERACT:
            item.add_marker(skip)
