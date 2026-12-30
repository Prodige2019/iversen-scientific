"""Tests de non-régression des correctifs « énoncés complets, saisie tolérante, domaine ».
Chaque cas vient d'un bug réel observé (signalé par l'utilisateur ou découvert à l'audit)."""
import pytest

from engine import intake, smart_input
from engine.domain_guard import natural_domain, raw_expr
from engine.pro_common import InputError, run_solver
from engine.router import classify, quick_solve
import sympy as sp


def last(text):
    sid, c = quick_solve(text)
    return sid, c.steps[-1].result_latex


# --- bug signalé : exp[log(x-5)] ---------------------------------------------------------------
def test_brackets_as_parentheses_and_domain_rejection():
    sid, res = last("exp[log(x-5)] + 2x = 7")
    assert sid == "equation" and "varnothing" in res        # x=4 est hors domaine (x-5>0 exigé)


def test_valid_solution_kept_inside_domain():
    sid, res = last("résoudre exp[ln(x-5)] + x = 9")
    assert "7" in res


def test_function_study_keeps_domain_of_unsimplified_expression():
    sid, res = last("f(x) = exp[log(x-5)] + x")
    assert sid == "function_study" and "5" in res and "infty" in res


def test_natural_domain_sets():
    assert natural_domain("exp(log(x-5))") == sp.Interval.open(5, sp.oo)
    assert natural_domain("sqrt(x-1)/(x-3)") == sp.Union(sp.Interval.Ropen(1, 3), sp.Interval.open(3, sp.oo))
    assert natural_domain("x**2+1") == sp.S.Reals


@pytest.mark.parametrize("txt", ["{x+1}*2 = 8", "résoudre [x+1]*2 = 8", "\\frac{x+1}{2} = 3"])
def test_grouping_symbols_and_latex(txt):
    assert last(txt)[0] == "equation"


# --- familles d'exercices qui n'étaient pas reconnues -------------------------------------------
@pytest.mark.parametrize("txt,sid", [
    ("calculer 3/4 + 5/6", "calculate"), ("2+3*4", "calculate"), ("sqrt(50)", "calculate"),
    ("simplifier (x^2-1)/(x-1)", "simplify_expr"), ("développer (x+1)^3", "expand_expr"),
    ("factoriser x^2-5x+6", "factor_expr"), ("factoriser 84", "factorisation"),
    ("décomposer en éléments simples (3x+5)/((x-1)(x+2))", "partial_fractions"),
    ("somme de k=1 à n de k^2", "series_sum"), ("somme de 1 à n de k", "series_sum"),
    ("développement limité de exp(x) à l'ordre 4 en 0", "taylor"),
    ("z = 3+4i module", "complex_nb"), ("u(n+1)=2u(n)+1, u0=3", "sequence_calc"),
    ("B(10;1/3) P(X=4)", "binomial_calc"), ("A(1;2) B(3;5) distance AB", "segment"),
    ("résoudre y' = 2y", "ode"), ("∫ x e^x dx", "primitive_integral"),
    ("résoudre le système 2x+3y=7 et x-y=1", "system"), ("moyenne de 3;5;7;9", "descriptive"),
])
def test_new_intents(txt, sid):
    assert classify(txt)[0] == sid


def test_interval_restriction():
    sid, res = last("résoudre cos(x)=sin(x) sur [0;2pi]")
    assert "pi" in res and "4" in res


def test_ode_verb_is_not_parsed_as_letters():
    sid, res = last("résoudre y' = 2y")
    assert "e^{2 x}" in res


def test_natural_language_in_formula_is_refused_not_garbled():
    with pytest.raises(InputError):
        run_solver("equation", {"eq": "résoudre bonjour = 3", "domain": "ℝ"})


def test_unrecognized_gives_suggestions():
    from engine.router import Unrecognized
    with pytest.raises(Unrecognized) as e:
        classify("x^2-5x+6")
    ids = [s["solver_id"] for s in e.value.suggestions]
    assert "factor_expr" in ids and "function_study" in ids


def test_numbering_does_not_eat_decimals_or_minus():
    assert classify("2.5x+1=3")[0] == "equation"
    assert classify("-2x+1=0")[0] == "equation"
    assert classify("2) Calculer 1/2+1/3")[0] == "calculate"


# --- énoncés complets -----------------------------------------------------------------------------
STATEMENT = """Exercice 1
Soit f(x) = x^2*exp(x)
1) Calculer f'(x)
2) Étudier les variations de f
3) Calculer f(2)
4) Résoudre f(x) = 0
Exercice 2
a) Résoudre exp[ln(x-5)] + 2x = 7
b) Factoriser x^2-5x+6"""


def test_statement_is_split_and_context_expanded():
    items = intake.split_statement(STATEMENT)
    assert len(items) == 6
    defs = smart_input.extract_function_definitions(items[0]["group"])
    assert defs["f"] == "x^2*exp(x)"
    q = intake.solve_one(items[3]["text"], defs, None)["text"]
    assert "x^2*exp(x)" in q and "= 0" in q
    sid, _ = quick_solve(intake.solve_one(items[0]["text"], defs, None)["text"])
    assert sid == "derivative"


def test_solve_statement_one_failure_does_not_block_others():
    import app as A
    out = A.solve_statement("1) Résoudre 2x+3=11\n2) blabla incompréhensible\n3) Factoriser x^2-9")
    assert out["summary"] == {"total": 3, "solved": 2, "failed": 1}
    assert out["items"][1]["ok"] is False and "error" in out["items"][1]


def test_online_photo_payload_has_image_block(monkeypatch):
    from engine import online
    seen = {}

    def fake(payload, key):
        seen.update(payload)
        return {"content": [{"type": "text", "text": '{"title":"t","steps":[{"title":"s","latex":"1","explanation":"e"}],"final_latex":"1"}'}]}
    import settings_store
    monkeypatch.setattr(settings_store, "get_online_key", lambda: "k")
    c = online.ask_online("", transport=fake, image_b64="QUJD", image_type="image/png")
    assert seen["messages"][0]["content"][0]["type"] == "image" and c.steps


def test_integral_with_verb_and_star():
    from engine import router
    assert router.classify("Calculer ∫ x*e^x dx")[0] == "primitive_integral"
    sid, p = router.classify("∫0^1 x^2 dx")
    assert (p["a"], p["b"]) == ("0", "1")


def test_soit_definition_same_line():
    from engine import intake
    r = intake.solve_one("Soit f(x)=exp[log(x-5)]+x. Étudier f.", {}, None)
    assert r["defs"]["f"] == "exp(log(x-5))+x"
    assert r["text"].startswith("Étudier") and "x-5" in r["text"]


def test_stacked_fractions_photo(tmp_path):
    """Fractions empilées (numérateur / barre / dénominateur) lues comme (num)/(den) puis résolues."""
    import pytest
    from PIL import Image, ImageDraw, ImageFont
    from ocr import extract_document, OCR_AVAILABLE
    if not OCR_AVAILABLE:
        pytest.skip("Tesseract absent")
    F = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    try:
        f, g = ImageFont.truetype(F, 40), ImageFont.truetype(F, 34)
    except OSError:
        pytest.skip("police absente")
    im = Image.new("RGB", (1000, 260), "white")
    d = ImageDraw.Draw(im)
    d.text((30, 60), "Calculer", font=f, fill="black")
    def frac(x, y, n, m):
        w = max(d.textlength(n, font=g), d.textlength(m, font=g)) + 16
        d.text((x + (w - d.textlength(n, font=g)) / 2, y - 50), n, font=g, fill="black")
        d.line((x, y, x + w, y), fill="black", width=3)
        d.text((x + (w - d.textlength(m, font=g)) / 2, y + 4), m, font=g, fill="black")
        return x + w
    x = frac(230, 100, "3", "4")
    d.text((x + 10, 68), "+", font=f, fill="black")
    frac(x + 50, 100, "5", "6")
    p = tmp_path / "f.png"
    im.save(p)
    r = extract_document(p)
    assert r["fractions"] == 2
    assert "(3)/(4)" in r["text"] and "(5)/(6)" in r["text"]


def test_ai_transcription_then_local_solve(monkeypatch):
    """Manuscrit : l'IA ne fait que TRANSCRIRE (transport simulé) ; le moteur local résout et vérifie."""
    import base64
    from fastapi.testclient import TestClient
    import app as appmod
    import settings_store
    from engine import online as on
    monkeypatch.setattr(settings_store, "get_online_key", lambda: "sk-test")
    seen = {}

    def fake(payload, key, timeout=60.0):
        seen["system"] = payload["system"]
        return {"content": [{"type": "text", "text": "1) Résoudre x^2-5x+6=0\n2) Calculer (3)/(4)+(5)/(6)"}]}
    monkeypatch.setattr(on, "default_transport", fake)
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
    r = TestClient(appmod.app).post("/api/photo-ai-solve", files={"image": ("a.png", png, "image/png")})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["summary"]["solved"] == 2 and "Recopie" in seen["system"]
    assert d["ocr"]["variant"] == "assistant"


def test_physics_text_local():
    from engine import router
    from engine.pro_common import run_solver
    sid, p = router.classify("Un train roule à 90 km/h pendant 2 h. Quelle distance parcourt-il ?")
    assert sid == "phys_text"
    c = run_solver(sid, p)
    assert "180" in c.steps[-1].result_latex or "1{,}8" in c.steps[-1].result_latex or "0.18" in c.steps[-1].result_latex
    sid, p = router.classify("Une résistance de 220 Ω est soumise à une tension de 12 V. Quelle est l'intensité du courant ?")
    assert "0{,}0545" in run_solver(sid, p).steps[-1].result_latex or "0.0545" in run_solver(sid, p).steps[-1].result_latex


def test_structures_2d_nested_root_exponent(tmp_path):
    import pytest
    from PIL import Image, ImageDraw, ImageFont
    from ocr import extract_document, OCR_AVAILABLE
    if not OCR_AVAILABLE:
        pytest.skip("Tesseract absent")
    F = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    try:
        f, g, sm = (ImageFont.truetype(F, n) for n in (40, 34, 24))
    except OSError:
        pytest.skip("police absente")
    im = Image.new("RGB", (1100, 460), "white")
    d = ImageDraw.Draw(im)
    tl = lambda s, fn: d.textlength(s, font=fn)
    d.text((30, 30), "1) Résoudre x", font=f, fill="black")
    x0 = 30 + tl("1) Résoudre x", f)
    d.text((x0 + 2, 22), "2", font=sm, fill="black")
    d.text((x0 + 22, 30), "- 5x + 6 = 0", font=f, fill="black")
    d.text((30, 130), "2) Résoudre", font=f, fill="black")
    rx, ry = 275, 125
    d.line((rx, ry + 30, rx + 8, ry + 48), fill="black", width=3)
    d.line((rx + 8, ry + 48, rx + 20, ry), fill="black", width=3)
    d.line((rx + 20, ry, rx + 130, ry), fill="black", width=3)
    d.text((rx + 28, ry + 4), "x + 3", font=f, fill="black")
    d.text((rx + 150, 130), "= x - 3", font=f, fill="black")
    d.text((30, 290), "3) Calculer", font=f, fill="black")
    xx, yy = 290, 300
    d.text((xx + 70 - tl("1", g) / 2, yy - 50), "1", font=g, fill="black")
    d.line((xx, yy, xx + 140, yy), fill="black", width=3)
    d.text((xx + 10, yy + 26), "1 +", font=g, fill="black")
    w = tl("1", sm) + 16
    d.text((xx + 70 + (w - tl("1", sm)) / 2, yy + 66 - int(sm.size * 1.45)), "1", font=sm, fill="black")
    d.line((xx + 70, yy + 66, xx + 70 + w, yy + 66), fill="black", width=3)
    d.text((xx + 70 + (w - tl("2", sm)) / 2, yy + 70), "2", font=sm, fill="black")
    p = tmp_path / "s.png"
    im.save(p)
    t = extract_document(p)["text"].replace(" ", "")
    assert "x^2-5x+6=0" in t
    assert "sqrt(x+3)=x-3" in t
    assert "(1)/(1+(1)/(2))" in t


def test_degraded_photo_is_still_read(tmp_path):
    """Page penchée, ombre, grain, flou léger, JPEG : le prétraitement « photo » doit rendre les lignes lisibles."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    from ocr import reader
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 30)
    im = Image.new("RGB", (1400, 420), (244, 242, 236))
    d = ImageDraw.Draw(im)
    for i, t in enumerate(["Exercice 1", "1) Résoudre 2x + 3 = 11", "2) Calculer 5 + 7", "3) Résoudre x + 1 = 4"]):
        d.text((60, 40 + i * 70), t, font=font, fill=(30, 30, 35))
    im = im.rotate(2.5, expand=True, fillcolor=(244, 242, 236))
    rng = np.random.default_rng(3)
    a = np.asarray(im).astype(float) * np.linspace(0.75, 1, im.width)[None, :, None] + rng.normal(0, 8, (im.height, im.width, 3))
    im = Image.fromarray(np.clip(a, 0, 255).astype("uint8")).filter(ImageFilter.GaussianBlur(0.8))
    p = tmp_path / "photo.jpg"
    im.save(p, quality=60)
    txt = reader.extract_document(p)["text"]
    flat = txt.replace(" ", "")          # l'espacement dépend de la version de Tesseract
    assert "Résoudre2x+3=11" in flat and "Résoudrex+1=4" in flat
    assert "Résoudre x+1=4" in txt.replace("  ", " ") or "Résoudre x + 1 = 4" in txt

