"""
API — expose le moteur de correction (engine/) sur HTTP, pour l'appeler depuis
n'importe quel client (web ici, Flutter plus tard : même contrat d'API).

Lancer :
    pip install -r requirements.txt
    uvicorn app:app --reload --port 8000

Puis ouvrir frontend/index.html dans un navigateur (il appelle localhost:8000).
"""
import concurrent.futures
import time
import multiprocessing as mp
import os
import sys
import tempfile
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from engine import (
    analyze, write_correction, correction_to_dict,
    solve_equation, write_equation_correction,
    solve_inequality, write_inequality_correction,
    solve_system, write_system_correction,
    analyze_sequence, write_sequence_correction,
    analyze_binomial, write_binomial_correction,
    analyze_complex, write_complex_correction,
    analyze_matrix, compute_matrix_operation,
    write_matrix_correction, write_matrix_operation_correction,
    analyze_geometry, write_geometry_correction,
    balance_equation, write_chemistry_correction,
    analyze_circuit, write_circuit_correction,
    analyze_kinematics, write_kinematics_correction,
    analyze_thin_lens, write_optics_correction,
    analyze_stoichiometry, write_stoichiometry_correction,
    analyze_sensible_heat, analyze_latent_heat, write_thermodynamics_correction,
    analyze_integral, write_integral_correction,
)
from ocr import extract_text, clean_text, to_canonical_expression, OcrParseError, OcrUnavailableError, OCR_AVAILABLE
from ocr.reader import extract_line_candidates, extract_document
from export_engine import export_correction_to_pdf, export_correction_to_docx
from plot_engine import plot_function_analysis_bytes, plot_function_analysis_data
import history_store
import settings_store
from engine import router as pro_router
from engine import intake, smart_input
from engine import online as online_mod
from engine.pro_common import GuardError, InputError, NotRecognized, guard_dangerous, run_solver

_SUPERSCRIPTS = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def to_display(expr_str: str) -> str:
    """Convertit une expression en notation Python ('x**3 - 3*x + 2') en une
    version lisible pour l'affichage seulement ('x³ - 3x + 2') : exposants en
    caractères Unicode, multiplication implicite. Ne touche jamais au champ
    original envoyé au moteur (function_str, etc.), qui reste inchangé et
    reste donc toujours calculable."""
    import re
    def _exp_repl(m):
        return m.group(1) + m.group(2).translate(_SUPERSCRIPTS)
    s = re.sub(r"([A-Za-z0-9\)])\*\*(\d+)", _exp_repl, expr_str)
    s = re.sub(r"(\d)\*([A-Za-z\(])", r"\1\2", s)
    s = s.replace("*", "×")
    return s


app = FastAPI(title="Iversen Scientific — Moteur de correction (Phase 1 + OCR)")

# CORS : le frontend web ET la version bureau sont servis en same-origin par
# cette même API FastAPI (voir frontend/index.html : `const API = ""`, et
# run_desktop.py qui ouvre http://127.0.0.1:8000) — CORS n'est donc pas requis
# pour l'usage normal (le navigateur n'applique pas cette restriction pour des
# requêtes same-origin). L'app mobile Flutter n'est pas non plus concernée : un
# client HTTP natif n'envoie pas d'en-tête Origin, CORS ne s'y applique pas.
#
# `allow_origins=["*"]` restait donc une ouverture inutile — et concrètement
# dangereuse une fois l'app installée en local : n'importe quel site visité
# dans le navigateur de l'utilisateur pouvait, pendant que le serveur local
# tourne, interroger http://127.0.0.1:8000/api/... en arrière-plan (ex: lire
# tout l'historique d'exercices) puisque le serveur répondait "oui" à
# n'importe quelle origine. On restreint donc par défaut aux origines locales
# légitimes, avec une échappatoire par variable d'environnement pour un
# déploiement hébergé avec un frontend sur un domaine séparé.
_default_cors_origins = [
    "http://127.0.0.1:8000", "http://localhost:8000",
    "http://127.0.0.1:5173", "http://localhost:5173",  # ports de dev usuels
]
_env_cors_origins = os.environ.get("IVERSEN_CORS_ORIGINS", "").strip()
_cors_origins = (
    [o.strip() for o in _env_cors_origins.split(",") if o.strip()]
    if _env_cors_origins else _default_cors_origins
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Le moteur symbolique est déterministe mais certaines entrées transcendantes
# pathologiques pourraient en théorie rendre un sous-calcul SymPy très lent.
# On borne chaque requête dans le temps par défense en profondeur, en plus des
# garde-fous déjà en place dans engine/functions.py (voir _domain_pieces).
REQUEST_TIMEOUT_SECONDS = 10

# IMPORTANT — pourquoi un processus dédié par requête, et pas un ThreadPoolExecutor :
#
# La version précédente soumettait chaque calcul à un ThreadPoolExecutor partagé
# (4 workers) et abandonnait juste l'attente avec future.result(timeout=...) en
# cas de dépassement. Mais annuler l'ATTENTE ne stoppe pas le THREAD : un calcul
# SymPy resté bloqué (équation pathologique, racines symboliques très lourdes...)
# continuait de tourner indéfiniment en arrière-plan, en tenant occupé un des 4
# emplacements du pool pour de bon. À l'usage, ces threads « zombies »
# s'accumulaient et finissaient par épuiser tout le pool — si bien que des
# requêtes ensuite parfaitement anodines et rapides (ex: tracer la courbe de
# (x³-1)/(x+2), qui se calcule en réalité en moins d'une seconde) se
# retrouvaient à attendre un emplacement libre... et expiraient elles aussi,
# avec le même message trompeur « trop complexe ». De plus, le GIL de Python
# fait qu'un calcul SymPy (pur Python, CPU-bound) dans un thread peut ralentir
# tous les autres threads du même processus pendant qu'il tourne.
#
# On isole donc chaque requête dans son propre processus système : si elle
# dépasse le délai, on la termine réellement (terminate/kill), ce qui libère
# la mémoire ET le CPU immédiatement, sans jamais pouvoir affamer les requêtes
# suivantes. C'est aussi une isolation plus sûre : un crash bas niveau d'une
# dépendance (matplotlib, tesseract...) sur une entrée pathologique ne peut
# pas faire tomber tout le serveur, juste ce process-là.
#
# "forkserver" plutôt que "fork" : uvicorn/Starlette exécutent les endpoints
# synchrones dans un pool de threads. Appeler fork() depuis un processus déjà
# multi-thread est une source connue de deadlocks (un verrou détenu par un
# autre thread au moment du fork reste bloqué pour toujours dans l'enfant, qui
# n'a hérité que du thread appelant). "forkserver" évite ce piège : un
# processus auxiliaire dédié, lancé au démarrage AVANT que d'autres threads
# n'existent, se charge de dupliquer les workers à la demande. C'est pour ça
# que chaque tâche est désormais une fonction nommée au niveau du module
# (ci-dessous, _task_*) plutôt qu'une closure : forkserver (comme spawn, son
# repli sur Windows) a besoin de pouvoir sérialiser la cible par référence.
_MP_START_METHOD = (
    "forkserver" if "forkserver" in mp.get_all_start_methods()
    else "spawn" if "spawn" in mp.get_all_start_methods()
    else None
)
# Cas particulier : ce même fichier tourne aussi embarqué sur Android via
# Chaquopy (voir iversen_mobile/android/app/src/main/python/), où le moteur
# Python est intégré dans le processus applicatif unique de l'app — il n'y a
# ni fork() ni possibilité de lancer un second interpréteur Python (sandbox
# Android). `multiprocessing` peut y sembler disponible côté API sans
# fonctionner réellement à l'exécution (blocage silencieux, crash natif...).
# On désactive donc explicitement l'isolation par processus sur Android et on
# se rabat sur le mode thread ci-dessous — moins strict sur les blocages,
# mais sans risque de casser l'app, et acceptable ici car un téléphone n'a
# qu'un seul utilisateur à la fois (pas de scénario d'épuisement d'un pool
# partagé entre plusieurs utilisateurs concurrents comme sur un serveur).
_IS_ANDROID = any(k in os.environ for k in ("ANDROID_ARGUMENT", "ANDROID_ROOT", "ANDROID_DATA"))
if _IS_ANDROID or os.environ.get("IVERSEN_FORCE_THREADS") == "1":  # 2e cas : simuler Android (tests)
    _MP_START_METHOD = None
_MP_CTX = mp.get_context(_MP_START_METHOD) if _MP_START_METHOD else None


def _isolated_worker(target, args, kwargs, result_queue) -> None:
    try:
        result_queue.put(("ok", target(*args, **kwargs)))
    except Exception as e:  # noqa: BLE001 — on relaie l'erreur telle quelle au process parent
        result_queue.put(("error", e))


class _Cutoff(BaseException):
    """Injectée dans un thread de calcul qui dépasse son délai (BaseException : non avalée par `except Exception`)."""


def _run_in_killable_thread(target, args, kwargs, timeout: float):
    import ctypes
    import threading
    box: dict = {}

    def runner():
        try:
            box["ok"] = target(*args, **kwargs)
        except _Cutoff:
            box["cut"] = True
        except BaseException as e:  # noqa: BLE001 - relayé tel quel à l'appelant
            box["err"] = e

    t = threading.Thread(target=runner, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        for _ in range(20):  # on insiste : l'exception n'est levée qu'entre deux instructions Python
            ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(t.ident), ctypes.py_object(_Cutoff))
            t.join(0.25)
            if not t.is_alive():
                break
        raise concurrent.futures.TimeoutError()
    if "err" in box:
        raise box["err"]
    return box.get("ok")


def _guard_inputs(args, kwargs) -> None:
    """Point de passage UNIQUE de tous les calculs : refuse les saisies pathologiques (9**9**9, 100000!...)
    avant de lancer quoi que ce soit, y compris pour les anciens moteurs."""
    def walk(o, depth=0):
        if depth > 6:
            return
        if isinstance(o, str):
            guard_dangerous(o)
        elif hasattr(o, "model_dump"):      # pydantic v2 (bureau)
            walk(o.model_dump(), depth + 1)
        elif hasattr(o, "dict"):            # pydantic v1 (Android : Chaquopy n'a pas de pydantic 2)
            walk(o.dict(), depth + 1)
        elif isinstance(o, dict):
            for v in o.values():
                walk(v, depth + 1)
        elif isinstance(o, (list, tuple)):
            for v in o:
                walk(v, depth + 1)
    walk(list(args) + list(kwargs.values()))


def run_isolated(target, *args, timeout: float = REQUEST_TIMEOUT_SECONDS, **kwargs):
    """Exécute target(*args, **kwargs) avec une vraie coupure au bout de `timeout`
    secondes (voir la note ci-dessus). Lève concurrent.futures.TimeoutError si le
    délai est dépassé, pour rester compatible avec le code d'erreur existant des
    endpoints (HTTP 422, message « trop complexe »)."""
    _guard_inputs(args, kwargs)
    if _MP_CTX is None:
        # Repli (Android/Chaquopy) : pas de processus à tuer. On exécute dans un thread dédié et,
        # au dépassement du délai, on LUI INJECTE UNE EXCEPTION (PyThreadState_SetAsyncExc) : SymPy
        # étant du Python pur, le calcul s'arrête réellement au prochain point de contrôle au lieu de
        # continuer à chauffer le téléphone en arrière-plan. Délai x3 : un téléphone est plus lent.
        return _run_in_killable_thread(target, args, kwargs, timeout * (3 if _IS_ANDROID else 1))

    result_queue = _MP_CTX.Queue()
    proc = _MP_CTX.Process(target=_isolated_worker, args=(target, args, kwargs, result_queue))
    proc.start()
    proc.join(timeout)

    if proc.is_alive():
        proc.terminate()
        proc.join(2)
        if proc.is_alive():
            proc.kill()
            proc.join()
        raise concurrent.futures.TimeoutError()

    if not result_queue.empty():
        status, payload = result_queue.get()
        if status == "error":
            raise payload
        return payload

    # Le process s'est terminé sans rien renvoyer (crash bas niveau imprévu,
    # ex. segfault d'une dépendance native) : on le signale explicitement
    # plutôt que de laisser l'appelant deviner pourquoi il n'y a pas de résultat.
    raise RuntimeError("Le calcul a échoué de manière inattendue (processus interrompu).")

MAX_UPLOAD_BYTES = 8 * 1024 * 1024  # 8 Mo, suffisant pour une photo de cahier compressée


class CorrectionRequest(BaseModel):
    function_str: str
    exercise_title: str = "Étude de fonction"


class EquationRequest(BaseModel):
    equation_str: str
    exercise_title: str = "Résolution d'équation"


class InequalityRequest(BaseModel):
    inequality_str: str
    exercise_title: str = "Résolution d'inéquation"


class SystemRequest(BaseModel):
    equations: list  # liste de chaines "a*x + b*y + ... = c" — 2, 3, 4 equations
    exercise_title: str = "Résolution de système"


class IntegralRequest(BaseModel):
    function_str: str
    a_str: Optional[str] = None  # borne inferieure ; absente => primitive seule
    b_str: Optional[str] = None  # borne superieure
    exercise_title: str = "Calcul intégral"


class SequenceRequest(BaseModel):
    first_term_str: str
    recurrence_str: str
    start_index: int = 0
    exercise_title: str = "Étude de suite"


class BinomialRequest(BaseModel):
    n: int
    p_str: str
    k: Optional[int] = None
    exercise_title: str = "Loi binomiale"


class ComplexRequest(BaseModel):
    z_str: str
    exercise_title: str = "Étude d'un nombre complexe"


class MatrixRequest(BaseModel):
    rows: list
    exercise_title: str = "Étude d'une matrice"


class MatrixOperationRequest(BaseModel):
    rows_a: list
    rows_b: list
    operation: str  # "somme" | "produit"
    exercise_title: str = "Opération matricielle"


class GeometryRequest(BaseModel):
    A: list
    B: list
    C: Optional[list] = None
    exercise_title: str = "Géométrie analytique"


class ChemistryRequest(BaseModel):
    equation_str: str
    exercise_title: str = "Équilibrage d'équation chimique"


class CircuitRequest(BaseModel):
    resistances: list
    topology: str  # "série" | "parallèle"
    voltage: str
    exercise_title: str = "Circuit électrique"


class KinematicsRequest(BaseModel):
    x0: str
    v0: str
    a: str
    t: str
    exercise_title: str = "Cinématique (MRUV)"


class OpticsRequest(BaseModel):
    f: str
    OA: str
    exercise_title: str = "Optique — lentille mince convergente"


class StoichiometryRequest(BaseModel):
    equation_str: str
    known_compound: str
    amount: str
    amount_type: str  # "mol" | "g"
    exercise_title: str = "Stœchiométrie"


class ThermodynamicsRequest(BaseModel):
    mode: str  # "sensible" | "latente"
    mass: str
    specific_heat: Optional[str] = None
    t_initial: Optional[str] = None
    t_final: Optional[str] = None
    latent_heat: Optional[str] = None
    exercise_title: str = "Calorimétrie"


@app.get("/api/health")
def health():
    return {
        "status": "ok", "engine": "sympy", "llm_used": False,
        "ocr": "tesseract" if OCR_AVAILABLE else None,
        "online_configured": bool(settings_store.get_online_key()),
        "solvers": len(pro_router.REGISTRY),
    }


def _task_correct(req: CorrectionRequest):
    # Étude « pro » (tableau de variations, limites, asymptotes, convexité) en priorité ;
    # repli sur l'ancien moteur pour les cas qu'il gère mieux (rares) ou si le nouveau échoue.
    try:
        corr = run_solver("function_study", {"f": req.function_str})
        corr.exercise_title = req.exercise_title
        corr.function_str = req.function_str  # chaîne calculable (tracé, historique)
        return corr
    except GuardError:
        raise
    except Exception:  # noqa: BLE001
        pass
    analysis = analyze(req.function_str)
    return write_correction(req.exercise_title, req.function_str, analysis)


@app.post("/api/correct")
def correct(req: CorrectionRequest):
    try:
        correction = run_isolated(_task_correct, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Cette fonction est trop complexe pour être analysée automatiquement dans le temps imparti.",
        )
    return correction_to_dict(correction)


def _task_solve_equation_endpoint(req: EquationRequest):
    # Moteur « pro » en premier (changements de variable, familles +2kπ, valeurs
    # absolues, domaines, vérification) ; repli sur l'ancien moteur si le cas lui échappe.
    try:
        return run_solver("equation", {"eq": req.equation_str, "domain": "ℝ"})
    except GuardError:
        raise
    except Exception:  # noqa: BLE001
        pass
    analysis = solve_equation(req.equation_str)
    return write_equation_correction(req.exercise_title, req.equation_str, analysis)


@app.post("/api/solve-equation")
def solve_equation_endpoint(req: EquationRequest):
    try:
        correction = run_isolated(_task_solve_equation_endpoint, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Cette équation est trop complexe pour être résolue automatiquement dans le temps imparti.",
        )
    return correction_to_dict(correction)


def _task_solve_inequality_endpoint(req: InequalityRequest):
    try:
        return run_solver("inequality", {"ineq": req.inequality_str})
    except GuardError:
        raise
    except Exception:  # noqa: BLE001
        pass
    analysis = solve_inequality(req.inequality_str)
    return write_inequality_correction(req.exercise_title, req.inequality_str, analysis)


@app.post("/api/solve-inequality")
def solve_inequality_endpoint(req: InequalityRequest):
    try:
        correction = run_isolated(_task_solve_inequality_endpoint, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Cette inéquation est trop complexe pour être résolue automatiquement dans le temps imparti.",
        )
    return correction_to_dict(correction)


def _task_solve_system_endpoint(req: SystemRequest):
    try:
        return run_solver("system", {"eqs": "\n".join(str(e) for e in req.equations)})
    except GuardError:
        raise
    except Exception:  # noqa: BLE001
        pass
    analysis = solve_system(req.equations)
    return write_system_correction(req.exercise_title, req.equations, analysis)


@app.post("/api/solve-system")
def solve_system_endpoint(req: SystemRequest):
    try:
        correction = run_isolated(_task_solve_system_endpoint, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Ce système est trop complexe pour être résolu automatiquement dans le temps imparti.",
        )
    return correction_to_dict(correction)


def _task_analyze_integral_endpoint(req: IntegralRequest):
    analysis = analyze_integral(req.function_str, req.a_str, req.b_str)
    return write_integral_correction(req.exercise_title, req.function_str, analysis)


@app.post("/api/analyze-integral")
def analyze_integral_endpoint(req: IntegralRequest):
    try:
        correction = run_isolated(_task_analyze_integral_endpoint, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Ce calcul intégral est trop complexe pour être résolu automatiquement dans le temps imparti.",
        )
    return correction_to_dict(correction)


def _task_analyze_sequence_endpoint(req: SequenceRequest):
    analysis = analyze_sequence(req.first_term_str, req.recurrence_str, req.start_index)
    return write_sequence_correction(req.exercise_title, req.first_term_str, req.recurrence_str, analysis)


@app.post("/api/analyze-sequence")
def analyze_sequence_endpoint(req: SequenceRequest):
    try:
        correction = run_isolated(_task_analyze_sequence_endpoint, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Cette suite est trop complexe pour être étudiée automatiquement dans le temps imparti.",
        )
    return correction_to_dict(correction)


def _task_analyze_binomial_endpoint(req: BinomialRequest):
    analysis = analyze_binomial(req.n, req.p_str, req.k)
    return write_binomial_correction(req.exercise_title, req.n, req.p_str, req.k, analysis)


@app.post("/api/analyze-binomial")
def analyze_binomial_endpoint(req: BinomialRequest):
    try:
        correction = run_isolated(_task_analyze_binomial_endpoint, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Ce calcul est trop complexe pour être résolu automatiquement dans le temps imparti.",
        )
    return correction_to_dict(correction)


def _task_analyze_complex_endpoint(req: ComplexRequest):
    analysis = analyze_complex(req.z_str)
    return write_complex_correction(req.exercise_title, req.z_str, analysis)


@app.post("/api/analyze-complex")
def analyze_complex_endpoint(req: ComplexRequest):
    try:
        correction = run_isolated(_task_analyze_complex_endpoint, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Ce calcul est trop complexe pour être résolu automatiquement dans le temps imparti.",
        )
    return correction_to_dict(correction)


def _task_analyze_matrix_endpoint(req: MatrixRequest):
    analysis = analyze_matrix(req.rows)
    label = "M = " + str(req.rows)
    return write_matrix_correction(req.exercise_title, label, analysis)


@app.post("/api/analyze-matrix")
def analyze_matrix_endpoint(req: MatrixRequest):
    try:
        correction = run_isolated(_task_analyze_matrix_endpoint, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Ce calcul est trop complexe pour être résolu automatiquement dans le temps imparti.",
        )
    return correction_to_dict(correction)


def _task_matrix_operation_endpoint(req: MatrixOperationRequest):
    result = compute_matrix_operation(req.rows_a, req.rows_b, req.operation)
    label = f"{req.operation}({req.rows_a}, {req.rows_b})"
    return write_matrix_operation_correction(req.exercise_title, label, result)


@app.post("/api/matrix-operation")
def matrix_operation_endpoint(req: MatrixOperationRequest):
    try:
        correction = run_isolated(_task_matrix_operation_endpoint, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Cette opération est trop complexe pour être résolue automatiquement dans le temps imparti.",
        )
    return correction_to_dict(correction)


def _task_analyze_geometry_endpoint(req: GeometryRequest):
    analysis = analyze_geometry(req.A, req.B, req.C)
    label = f"A={req.A}, B={req.B}" + (f", C={req.C}" if req.C else "")
    return write_geometry_correction(req.exercise_title, label, analysis)


@app.post("/api/analyze-geometry")
def analyze_geometry_endpoint(req: GeometryRequest):
    try:
        correction = run_isolated(_task_analyze_geometry_endpoint, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Ce calcul est trop complexe pour être résolu automatiquement dans le temps imparti.",
        )
    return correction_to_dict(correction)


def _task_balance_equation_endpoint(req: ChemistryRequest):
    analysis = balance_equation(req.equation_str)
    return write_chemistry_correction(req.exercise_title, req.equation_str, analysis)


@app.post("/api/balance-equation")
def balance_equation_endpoint(req: ChemistryRequest):
    try:
        correction = run_isolated(_task_balance_equation_endpoint, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Cette équation est trop complexe pour être équilibrée automatiquement dans le temps imparti.",
        )
    return correction_to_dict(correction)


def _task_analyze_circuit_endpoint(req: CircuitRequest):
    analysis = analyze_circuit(req.resistances, req.topology, req.voltage)
    label = f"{req.topology}({req.resistances}, U={req.voltage})"
    return write_circuit_correction(req.exercise_title, label, analysis)


@app.post("/api/analyze-circuit")
def analyze_circuit_endpoint(req: CircuitRequest):
    try:
        correction = run_isolated(_task_analyze_circuit_endpoint, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Ce circuit est trop complexe pour être analysé automatiquement dans le temps imparti.",
        )
    return correction_to_dict(correction)


def _task_analyze_kinematics_endpoint(req: KinematicsRequest):
    analysis = analyze_kinematics(req.x0, req.v0, req.a, req.t)
    label = f"x0={req.x0}, v0={req.v0}, a={req.a}, t={req.t}"
    return write_kinematics_correction(req.exercise_title, label, analysis)


@app.post("/api/analyze-kinematics")
def analyze_kinematics_endpoint(req: KinematicsRequest):
    try:
        correction = run_isolated(_task_analyze_kinematics_endpoint, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Ce mouvement est trop complexe pour être analysé automatiquement dans le temps imparti.",
        )
    return correction_to_dict(correction)


def _task_analyze_optics_endpoint(req: OpticsRequest):
    analysis = analyze_thin_lens(req.f, req.OA)
    label = f"f'={req.f}, OA={req.OA}"
    return write_optics_correction(req.exercise_title, label, analysis)


@app.post("/api/analyze-optics")
def analyze_optics_endpoint(req: OpticsRequest):
    try:
        correction = run_isolated(_task_analyze_optics_endpoint, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Ce calcul est trop complexe pour être résolu automatiquement dans le temps imparti.",
        )
    return correction_to_dict(correction)


def _task_analyze_stoichiometry_endpoint(req: StoichiometryRequest):
    analysis = analyze_stoichiometry(req.equation_str, req.known_compound, req.amount, req.amount_type)
    return write_stoichiometry_correction(
        req.exercise_title, req.equation_str, req.known_compound, req.amount, req.amount_type, analysis
    )


@app.post("/api/analyze-stoichiometry")
def analyze_stoichiometry_endpoint(req: StoichiometryRequest):
    try:
        correction = run_isolated(_task_analyze_stoichiometry_endpoint, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Ce calcul est trop complexe pour être résolu automatiquement dans le temps imparti.",
        )
    return correction_to_dict(correction)


def _task_analyze_thermodynamics_endpoint(req: ThermodynamicsRequest):
    if req.mode == "sensible":
        if not all([req.specific_heat, req.t_initial, req.t_final]):
            raise ValueError("Le mode « sensible » requiert specific_heat, t_initial et t_final.")
        analysis = analyze_sensible_heat(req.mass, req.specific_heat, req.t_initial, req.t_final)
    elif req.mode == "latente":
        if not req.latent_heat:
            raise ValueError("Le mode « latente » requiert latent_heat.")
        analysis = analyze_latent_heat(req.mass, req.latent_heat)
    else:
        raise ValueError(f"Mode inconnu : « {req.mode} » (attendu : « sensible » ou « latente »).")
    return write_thermodynamics_correction(req.exercise_title, f"{req.mode}({req.mass})", analysis)


@app.post("/api/analyze-thermodynamics")
def analyze_thermodynamics_endpoint(req: ThermodynamicsRequest):
    try:
        correction = run_isolated(_task_analyze_thermodynamics_endpoint, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Ce calcul est trop complexe pour être résolu automatiquement dans le temps imparti.",
        )
    return correction_to_dict(correction)


def _task_ocr(image_bytes: bytes, suffix: str):
    """Isolé dans son propre processus, comme tous les autres calculs (voir
    run_isolated) — et pour une raison supplémentaire ici, propre à l'OCR :
    ces deux endpoints étaient déclarés `async def` alors que extract_text /
    extract_line_candidates sont des fonctions 100% synchrones et lourdes
    (OpenCV + Tesseract). Sous FastAPI, le code d'un `async def` s'exécute
    directement sur la boucle d'événements asyncio : un traitement d'image
    bloquant exécuté là ne bloque pas que CETTE requête, il gèle TOUT le
    serveur (donc toutes les autres requêtes, même sans rapport, pendant
    toute la durée du traitement). Les repasser par run_isolated corrige ce
    gel ET leur donne, comme au reste de l'API, une vraie coupure au bout du
    délai imparti si une image pathologique faisait ramer OpenCV/Tesseract.
    """
    with tempfile.NamedTemporaryFile(suffix=suffix) as tmp:
        tmp.write(image_bytes)
        tmp.flush()
        try:
            raw_text = extract_text(tmp.name, single_line=True)
        except OcrUnavailableError:
            raise  # laisser remonter tel quel, distinct d'une simple erreur de lecture
        except Exception as e:
            raise RuntimeError(f"Lecture de l'image impossible : {e}")

    cleaned = clean_text(raw_text)
    parse_error = None
    canonical = None
    try:
        canonical = to_canonical_expression(raw_text)
    except OcrParseError as e:
        parse_error = str(e)

    return {
        "raw_text": raw_text,
        "cleaned_text": cleaned,
        "suggested_function_str": canonical,  # None si le parsing a échoué
        "parse_error": parse_error,
        "note": (
            "Vérifiez toujours ce texte avant de lancer la correction : l'OCR "
            "généraliste confond parfois « ^ » (exposant) avec « * »."
        ),
    }


@app.post("/api/ocr")
async def ocr(image: UploadFile = File(...)):
    """Extrait le texte d'une photo/scan d'énoncé. Renvoie TOUJOURS le texte brut ET
    une proposition d'expression nettoyée pour confirmation/édition par l'utilisateur
    côté frontend — jamais envoyé directement au moteur de correction sans validation.

    Limite honnête (voir README) : Tesseract est un OCR généraliste, pas spécialisé
    maths. Le caractère « ^ » (exposant) est fréquemment mal lu (confondu avec « * »)
    sur du texte imprimé compact. Une photo nette, texte imprimé sur une seule ligne,
    fonctionne raisonnablement ; l'écriture manuscrite ou les fractions empilées non.
    """
    content = await image.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Image trop volumineuse (max 8 Mo).")

    suffix = Path(image.filename or "upload.png").suffix or ".png"
    try:
        return run_isolated(_task_ocr, content, suffix)
    except OcrUnavailableError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Cette image est trop longue à analyser dans le temps imparti.",
        )


def _task_ocr_page(image_bytes: bytes, suffix: str):
    with tempfile.NamedTemporaryFile(suffix=suffix) as tmp:
        tmp.write(image_bytes)
        tmp.flush()
        try:
            candidates = extract_line_candidates(tmp.name)
        except OcrUnavailableError:
            raise
        except Exception as e:
            raise RuntimeError(f"Lecture de l'image impossible : {e}")

    enriched = []
    for c in candidates:
        cleaned = clean_text(c["text"])
        suggested, parse_error = None, None
        try:
            suggested = to_canonical_expression(c["text"])
        except OcrParseError as e:
            parse_error = str(e)
        enriched.append({
            "raw_text": c["text"],
            "cleaned_text": cleaned,
            "math_likelihood": c["score"],
            "suggested_function_str": suggested,
            "parse_error": parse_error,
            "bbox": c["bbox"],
        })

    return {
        "candidates": enriched,
        "note": (
            "Plusieurs lignes ont été détectées sur la photo ; la plus probable est "
            "en tête de liste, mais vérifiez toujours avant de lancer la correction."
        ),
    }


@app.post("/api/ocr-page")
async def ocr_page(image: UploadFile = File(...)):
    """Pour une photo pleine page (énoncé pas pré-recadré) : détecte toutes les
    lignes de texte et les classe par vraisemblance d'être l'expression
    mathématique recherchée (plutôt qu'une consigne ou du texte environnant).
    Ne choisit jamais à la place de l'utilisateur — renvoie les meilleurs
    candidats, chacun passé au même nettoyage/parsing que /api/ocr, pour
    sélection et confirmation côté frontend."""
    content = await image.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Image trop volumineuse (max 8 Mo).")

    suffix = Path(image.filename or "upload.png").suffix or ".png"
    try:
        return run_isolated(_task_ocr_page, content, suffix)
    except OcrUnavailableError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Cette image est trop longue à analyser dans le temps imparti.",
        )


def _task_ocr_document(image_bytes: bytes, suffix: str, solve: bool):
    with tempfile.NamedTemporaryFile(suffix=suffix) as tmp:
        tmp.write(image_bytes)
        tmp.flush()
        try:
            doc = extract_document(tmp.name)
        except OcrUnavailableError:
            raise
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"Lecture de l'image impossible : {e}")
    return doc


@app.post("/api/photo-document")
async def photo_document(image: UploadFile = File(...)):
    """Photo d'une PAGE d'exercices -> texte multi-lignes éditable (OCR + corrections de confusions courantes).
    L'élève relit puis lance /api/solve-set sur l'ensemble."""
    content = await image.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Image trop volumineuse (max 8 Mo).")
    suffix = Path(image.filename or "upload.png").suffix or ".png"
    try:
        doc = run_isolated(_task_ocr_document, content, suffix, False, timeout=40)
    except OcrUnavailableError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(status_code=422, detail="Cette image est trop longue à analyser dans le temps imparti.")
    if not doc["text"].strip():
        raise HTTPException(status_code=422, detail="Aucun texte lisible sur la photo. Rapprochez-vous, éclairez la page, ou saisissez l'énoncé.")
    return doc


@app.post("/api/photo-solve")
async def photo_solve(image: UploadFile = File(...)):
    """Photo -> OCR -> découpage en exercices -> correction de chaque question, en une seule requête."""
    doc = await photo_document(image)
    out = solve_statement(doc["text"])
    out["ocr"] = doc
    return out
def _use_written_domain(analysis, function_str: str) -> None:
    """Le tracé masque les points hors du domaine. L'ancien moteur calcule ce domaine sur l'expression SIMPLIFIÉE
    (exp(ln(4x-1)) devient 4x-1, définie partout) : on le remplace par le domaine de l'expression telle qu'écrite."""
    try:
        from engine.pro_calculus import domain_full
        analysis.domain, _ = domain_full(function_str, analysis.expr)
    except Exception:  # noqa: BLE001
        pass


def _task_plot_data_endpoint(req: CorrectionRequest):
    analysis = analyze(req.function_str)
    _use_written_domain(analysis, req.function_str)
    return plot_function_analysis_data(analysis, req.function_str)


@app.post("/api/plot-data")
def plot_data_endpoint(req: CorrectionRequest):
    """Version JSON du graphique (mêmes données que /api/plot, mais pour un
    rendu interactif côté frontend au lieu d'une image PNG statique)."""
    try:
        data = run_isolated(_task_plot_data_endpoint, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Ce graphique est trop complexe pour être généré automatiquement dans le temps imparti.",
        )
    return data


def _task_plot_endpoint(req: CorrectionRequest):
    analysis = analyze(req.function_str)
    _use_written_domain(analysis, req.function_str)
    return plot_function_analysis_bytes(analysis, req.function_str)


@app.post("/api/plot")
def plot_endpoint(req: CorrectionRequest):
    try:
        png_bytes = run_isolated(_task_plot_endpoint, req)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Ce graphique est trop complexe pour être généré automatiquement dans le temps imparti.",
        )
    return Response(content=png_bytes, media_type="image/png")


@app.post("/api/export-pdf")
def export_pdf_endpoint(correction: dict):
    """Reçoit le dict de correction déjà calculé (tel que renvoyé par n'importe lequel
    des endpoints /api/correct, /api/solve-equation, etc. — le frontend le renvoie tel
    quel après un premier appel) et produit un PDF téléchargeable. Générique sur les
    6 types d'exercice : le rendu ne dépend que de la structure Step/Correction, pas
    du type d'exercice d'origine."""
    if "steps" not in correction:
        raise HTTPException(status_code=400, detail="Correction invalide : champ 'steps' manquant.")
    tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    tmp.close()
    try:
        export_correction_to_pdf(correction, tmp.name)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Échec de la génération du PDF : {e}")
    filename = (correction.get("exercise_title") or "correction").replace(" ", "_").replace("/", "-") + ".pdf"
    return FileResponse(tmp.name, media_type="application/pdf", filename=filename)


@app.post("/api/export-docx")
def export_docx_endpoint(correction: dict):
    """Même principe que /api/export-pdf, pour un document Word."""
    if "steps" not in correction:
        raise HTTPException(status_code=400, detail="Correction invalide : champ 'steps' manquant.")
    tmp = tempfile.NamedTemporaryFile(suffix=".docx", delete=False)
    tmp.close()
    try:
        export_correction_to_docx(correction, tmp.name)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Échec de la génération du DOCX : {e}")
    filename = (correction.get("exercise_title") or "correction").replace(" ", "_").replace("/", "-") + ".docx"
    return FileResponse(
        tmp.name,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=filename,
    )


# ---------------------------------------------------------------------------
# Catalogue unifié de solveurs (maths, physique, chimie — de la 6e à l'université)
# ---------------------------------------------------------------------------

class SolveRequest(BaseModel):
    solver_id: str
    params: dict = {}


class QuickRequest(BaseModel):
    text: str


class OcrTextRequest(BaseModel):
    lines: list


class OnlineRequest(BaseModel):
    problem: str
    level: str = ""


class OnlineKeyRequest(BaseModel):
    key: str


def _task_solve(solver_id: str, params: dict):
    return run_solver(solver_id, params)


def _task_quick(text: str):
    try:
        sid, corr = pro_router.quick_solve(text)
        return sid, corr
    except InputError as e:
        if str(e) != "CHIMIE":
            raise
    analysis = balance_equation(text)
    return "chemistry_balance", write_chemistry_correction("Équilibrage d'équation chimique", text, analysis)


def _solver_errors(fn, *args):
    try:
        return run_isolated(fn, *args)
    except InputError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(
            status_code=422,
            detail="Ce calcul est trop long pour le moteur local. Réduisez l'exercice ou utilisez le mode en ligne.",
        )


# ---------------------------------------------------------------------------
# Série d'exercices : import (photo/PDF/Word/texte), découpage, correction par lot
# ---------------------------------------------------------------------------

class SegmentRequest(BaseModel):
    text: str = ""
    lines: list = []
    ocr: bool = False


class BatchRequest(BaseModel):
    items: list


MAX_BATCH_ITEMS = 25


def _mark_uncertain(seg: dict, suspect: list, keep: bool = False) -> None:
    """Questions dont la lecture n'est pas confirmée par une seconde lecture : `uncertain` (à vérifier avant de corriger)."""
    import re as _re

    def n(t):
        return _re.sub(r"[^0-9a-zà-ÿ=+<>^/*()\[\]]", "", str(t).lower())
    sus = [n(t) for t in suspect if len(n(t)) >= 4]
    for ex in seg.get("exercises", []):
        for it in ex.get("items", []):
            t = n(it.get("text", ""))
            it["uncertain"] = (keep and bool(it.get("uncertain"))) or (bool(t) and any(t in s or s in t for s in sus))


def _task_import(filename: str, data: bytes):
    from engine.documents import extract_document
    from engine.segment import segment_lines
    ex = extract_document(filename, data)
    seg = segment_lines(ex["lines"])
    _mark_uncertain(seg, ex.get("suspect") or [])
    return {
        "extraction": {"kind": ex["kind"], "pages": ex.get("pages"), "needs_ocr": ex.get("needs_ocr", False),
                       "warnings": ex.get("warnings", []), "n_lines": len(ex["lines"])},
        "segmentation": seg,
        "text": "\n".join(ex["lines"]),
    }


async def _cross_check_with_assistant(out: dict, data: bytes, ctype: str) -> dict:
    """Troisième lecture, indépendante de l'OCR : l'assistant transcrit la photo ; toute question dont le texte diverge est
    marquée `uncertain`. L'assistant ne corrige rien, il sert de témoin."""
    import base64
    from starlette.concurrency import run_in_threadpool
    from ocr.reader import diverging_lines
    try:
        text = await run_in_threadpool(online_mod.transcribe_image, base64.b64encode(data).decode("ascii"), ctype)
    except Exception:  # noqa: BLE001
        out["extraction"]["warnings"].append("Vérification par l'assistant indisponible (quota, connexion ou clé) : relisez les lignes.")
        return out
    ai = [l for l in text.splitlines() if l.strip()]
    bad = diverging_lines(out["text"].splitlines(), ai)
    _mark_uncertain(out["segmentation"], bad, keep=True)
    n = sum(1 for e in out["segmentation"]["exercises"] for i in e["items"] if i.get("uncertain"))
    out["extraction"]["warnings"].append(f"Lecture recoupée avec l'assistant : {n} ligne(s) à vérifier." if n else "Lecture recoupée avec l'assistant : aucune divergence.")
    return out


@app.post("/api/import-document")
async def import_document(file: UploadFile = File(...), verify: bool = False):
    """PDF, Word (.docx, équations comprises), texte ou image -> exercices détectés, prêts à être corrigés."""
    data = await file.read()
    try:
        out = run_isolated(_task_import, file.filename or "document", data, timeout=60)
    except InputError as e:
        if str(e) == "OCR_UNAVAILABLE":
            raise HTTPException(status_code=503, detail="La lecture d'image n'est pas disponible dans cette version : sur téléphone utilisez « Prendre une photo » ou « Galerie » ; sur ordinateur installez Tesseract.")
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(status_code=422, detail="Ce document est trop long à analyser. Essayez page par page.")
    if verify and (file.filename or "").lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff")) \
            and settings_store.get_online_key() and len(data) <= online_mod.MAX_IMAGE_BYTES:
        out = await _cross_check_with_assistant(out, data, file.content_type or "image/jpeg")
    if out["extraction"]["needs_ocr"]:
        out["extraction"]["warnings"].append("Ce PDF ne contient pas de texte (document scanné) : prenez-le en photo avec le bouton « Prendre une photo ».")
    return out


def _task_segment(lines: list, ocr: bool = False):
    from engine.segment import segment_lines
    return segment_lines([str(l) for l in lines], ocr)


@app.post("/api/segment")
def segment_endpoint(req: SegmentRequest):
    """Texte (ou lignes lues par l'OCR natif du téléphone) -> exercices et questions détectés."""
    lines = req.lines or req.text.splitlines()
    if not lines:
        raise HTTPException(status_code=400, detail="Aucun texte à analyser.")
    if len(lines) > 2000:
        raise HTTPException(status_code=400, detail="Document trop long (2000 lignes maximum).")
    try:
        return run_isolated(_task_segment, lines, req.ocr)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except concurrent.futures.TimeoutError:
        raise HTTPException(status_code=422, detail="Analyse trop longue.")


def _task_batch_one(statement: str, solver_id: str, params: dict):
    if solver_id:
        return solver_id, run_solver(solver_id, params)
    return pro_router.quick_solve(statement)


def _solve_one(item: dict) -> dict:
    from engine.segment import compose
    iid = str(item.get("id", ""))
    statement = compose(item.get("context", ""), item["text"]) if item.get("text") else str(item.get("statement", ""))
    try:
        sid, corr = run_isolated(_task_batch_one, statement, str(item.get("solver_id", "") or ""), item.get("params") or {})
        out = correction_to_dict(corr)
        label = "Équation chimique" if sid == "chemistry_balance" else pro_router.REGISTRY[sid].label if sid in pro_router.REGISTRY else sid
        return {"id": iid, "status": "ok", "solver_id": sid, "label": label, "statement": statement, "correction": out}
    except concurrent.futures.TimeoutError:
        return {"id": iid, "status": "timeout", "statement": statement,
                "message": "Calcul trop long pour le moteur local : simplifiez l'énoncé ou utilisez l'assistant en ligne."}
    except NotRecognized as e:
        return {"id": iid, "status": "unrecognized", "statement": statement, "message": str(e)}
    except InputError as e:
        return {"id": iid, "status": "error", "statement": statement, "message": str(e)}
    except ValueError as e:
        return {"id": iid, "status": "error", "statement": statement, "message": str(e)}
    except Exception:  # noqa: BLE001 - un exercice en échec ne doit jamais interrompre la série
        return {"id": iid, "status": "error", "statement": statement, "message": "Erreur inattendue sur cet exercice."}



def _run_commands(cmds: list):
    steps, finals, solved = [], [], 0
    for k, c in enumerate(cmds, 1):
        r = _solve_one({"id": "x", "text": c["command"]})
        tag = f"Partie {k}" + (f" — {c['label']}" if c["label"] else "")
        if r["status"] == "ok":
            solved += 1
            finals.append(r["correction"]["steps"][-1]["result_latex"])
            for j, st in enumerate(r["correction"]["steps"]):
                steps.append({**st, "title": (f"{tag} ({c['command']}) · " if j == 0 else f"{tag} · ") + st["title"]})
        else:
            finals.append(None)
            steps.append({"title": f"{tag} — non résolu", "result_latex": "\\text{non résolu}", "weight": 0, "is_complete": False,
                          "explanation": f"{c['command']} — {r.get('message', '')}", "rule_recalled": None, "warning": None})
    return steps, finals, solved


_ASSIST_STATE: dict = {}   # mémorise 60 s qu'une clé est refusée / le quota atteint / pas de réseau
_DOWN_MARKERS = ("clé", "quota", "connexion", "non configuré", "refusée")


def _assist_item(item: dict, res: dict, state: dict) -> dict:
    """Exercice que le moteur local n'a pas résolu (non reconnu, erreur, trop long) : l'assistant prend le relais.
    1) il TRADUIT l'énoncé en calculs que le moteur local résout (résultat vérifié, traduction faite deux fois en parallèle) ;
    2) sinon il RÉSOUT lui-même (réponse « non vérifiée »). Si l'assistant est injoignable (clé refusée, quota, pas de
    connexion), on le dit dans le message au lieu d'attendre des minutes sur chaque exercice."""
    statement = res.get("statement", "")
    if state.get("down"):
        res["message"] = f"{res.get('message', '')} — Assistant indisponible : {state['down']}".strip(" —")
        return res

    def tr(variant: str):
        return online_mod.formalize(statement + variant, timeout=30)
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            f1 = ex.submit(tr, "")
            f2 = ex.submit(tr, "\n\n(Reformule les calculs autrement si possible.)")
            cmds = f1.result()
            try:
                cmds2 = f2.result()
            except Exception:  # noqa: BLE001
                cmds2 = None
    except InputError as e:
        msg = str(e)
        if any(m in msg.lower() for m in _DOWN_MARKERS):
            state["down"] = msg
            state["until"] = time.time() + 60
            res["message"] = f"{res.get('message', '')} — Assistant indisponible : {msg}".strip(" —")
            return res
        cmds, cmds2 = None, None
    except Exception:  # noqa: BLE001
        cmds, cmds2 = None, None

    if cmds:
        steps, finals, solved = _run_commands(cmds)
        if solved == len(cmds):
            agree = None
            if cmds2:
                _, finals2, solved2 = _run_commands(cmds2)
                agree = solved2 > 0 and [f for f in finals if f] == [f for f in finals2 if f]
            if agree is True:
                note = "Calculs vérifiés par le moteur local. La traduction de l'énoncé a été faite deux fois, indépendamment : mêmes résultats."
            elif agree is False:
                note = "ATTENTION : deux traductions indépendantes de l'énoncé donnent des résultats différents. Contrôlez la mise en équation."
                steps[-1]["is_complete"] = False
            else:
                note = "Calculs vérifiés par le moteur local ; la traduction de l'énoncé n'a pas pu être recoupée : contrôlez qu'elle correspond à votre énoncé."
            steps[-1]["warning"] = note
            corr = {"exercise_title": "Énoncé traduit par l'assistant, calculé par le moteur local", "function_str": "",
                    "subject_line": statement[:120], "score": None, "score_max": 20, "steps": steps, "figure": None}
            return {"id": res["id"], "status": "ok", "solver_id": "assisted", "label": "Assistant + moteur local",
                    "statement": statement, "correction": corr}
    try:        # repli : l'assistant résout lui-même (non vérifié)
        corr = online_mod.ask_online(statement, transport=lambda p, k: online_mod.default_transport(p, k, 45))
        out = correction_to_dict(corr)
        if out["steps"]:
            out["steps"][-1]["warning"] = out["steps"][-1].get("warning") or "Réponse de l'assistant, NON vérifiée par le moteur : contrôlez-la."
        return {"id": res["id"], "status": "ok", "solver_id": "assistant_ai", "label": "Assistant (non vérifiée)",
                "statement": statement, "correction": out}
    except InputError as e:
        msg = str(e)
        if any(m in msg.lower() for m in _DOWN_MARKERS):
            state["down"] = msg
            state["until"] = time.time() + 60
        res["message"] = f"{res.get('message', '')} — Assistant : {msg}".strip(" —")
    except Exception:  # noqa: BLE001
        pass
    return res


@app.post("/api/solve-batch")
def solve_batch(req: BatchRequest):
    """Corrige plusieurs exercices ; chaque exercice est isolé : un échec n'empêche jamais les autres."""
    items = [i if isinstance(i, dict) else dict(i) for i in req.items]
    if not items:
        raise HTTPException(status_code=400, detail="Aucun exercice à corriger.")
    if len(items) > MAX_BATCH_ITEMS:
        raise HTTPException(status_code=400, detail=f"Trop d'exercices en une fois ({MAX_BATCH_ITEMS} maximum par envoi).")
    for i in items:
        if not (i.get("text") or i.get("statement") or i.get("solver_id")):
            raise HTTPException(status_code=400, detail="Un exercice est vide.")
    workers = 2 if _IS_ANDROID else 3
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(_solve_one, items))
    if settings_store.get_online_key():
        state = _ASSIST_STATE
        if state.get("down") and time.time() > state.get("until", 0):
            state.clear()
        todo = [k for k, r in enumerate(results) if r["status"] in ("unrecognized", "error", "timeout")]
        if todo:
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool2:
                done = list(pool2.map(lambda k: _assist_item(items[k], results[k], state), todo))
            for k, r in zip(todo, done):
                results[k] = r
    summary = {k: sum(1 for r in results if r["status"] == k) for k in ("ok", "unrecognized", "error", "timeout")}
    return {"results": results, "summary": summary}



@app.get("/api/catalog")
def catalog():
    return pro_router.catalog()


@app.post("/api/solve")
def solve_any(req: SolveRequest):
    corr = _solver_errors(_task_solve, req.solver_id, req.params)
    out = correction_to_dict(corr)
    out["solver_id"] = req.solver_id
    return out


@app.post("/api/quick")
def quick(req: QuickRequest):
    sid, corr = _solver_errors(_task_quick, req.text)
    out = correction_to_dict(corr)
    out["solver_id"] = sid
    return out


class SolveSetRequest(BaseModel):
    text: str


SET_TOTAL_BUDGET_SECONDS = 120


def solve_statement(text: str) -> dict:
    """Résout un énoncé complet : chaque question est isolée (timeout propre, erreur propre)."""
    import time as _t
    start = _t.monotonic()
    items = intake.split_statement(text)
    results = []
    for it in items:
        defs = smart_input.extract_function_definitions(it.get("group", ""))
        prep = intake.solve_one(it["text"], defs, None)
        row = {"label": it["label"], "text": it["text"], "query": prep["text"], "ok": False}
        if _t.monotonic() - start > SET_TOTAL_BUDGET_SECONDS:
            row["error"] = "Question non traitée : temps total dépassé. Relancez-la seule."
            results.append(row)
            continue
        try:
            sid, corr = run_isolated(_task_quick, prep["text"])
            row.update(ok=True, solver_id=sid, solver_label=pro_router.REGISTRY[sid].label if sid in pro_router.REGISTRY else sid,
                       correction=correction_to_dict(corr))
        except InputError as e:
            row["error"] = str(e)
            row["suggestions"] = getattr(e, "suggestions", [])
        except concurrent.futures.TimeoutError:
            row["error"] = "Calcul trop long pour le moteur local."
        except Exception as e:  # noqa: BLE001
            row["error"] = f"Question non résolue ({type(e).__name__})."
        results.append(row)
    solved = sum(1 for r in results if r["ok"])
    return {"items": results, "summary": {"total": len(results), "solved": solved, "failed": len(results) - solved}}


@app.post("/api/solve-set")
def solve_set(req: SolveSetRequest):
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="Saisissez ou collez un énoncé.")
    if len(req.text) > 8000:
        raise HTTPException(status_code=400, detail="Énoncé trop long (8000 caractères maximum).")
    return solve_statement(req.text)


@app.post("/api/ocr-text")
def ocr_text(req: OcrTextRequest):
    """Reçoit des lignes de texte déjà lues (OCR natif du téléphone : Google ML Kit) et
    renvoie, pour chacune, le nettoyage, la fonction suggérée et le type d'exercice détecté."""
    out = []
    for raw in req.lines[:40]:
        raw = str(raw)
        cleaned = clean_text(raw)
        try:
            fn = to_canonical_expression(raw)
            err = None
        except OcrParseError as e:
            fn, err = None, str(e)
        out.append({
            "raw_text": raw, "cleaned_text": cleaned, "suggested_function_str": fn, "parse_error": err,
            "detected": pro_router.classify_ocr_line(raw),
        })
    return {"candidates": out}


@app.get("/api/online-status")
def online_status():
    return {"configured": bool(settings_store.get_online_key())}


@app.post("/api/online-key")
def online_key_set(req: OnlineKeyRequest):
    if len(req.key.strip()) < 10:
        raise HTTPException(status_code=400, detail="Clé trop courte.")
    settings_store.set_online_key(req.key)
    return {"configured": True}


@app.delete("/api/online-key")
def online_key_delete():
    settings_store.clear_online_key()
    return {"configured": bool(settings_store.get_online_key())}


class OnlineConfigRequest(BaseModel):
    provider: str = "auto"
    model: str = ""
    base_url: str = ""


@app.get("/api/online-config")
def online_config_get():
    cfg = settings_store.get_online_config()
    key = settings_store.get_online_key() or ""
    return {**cfg, "detected": online_mod.detect_provider(key, cfg["provider"]) if key else None,
            "providers": online_mod.PROVIDER_LABELS}


@app.post("/api/online-config")
def online_config_set(req: OnlineConfigRequest):
    if req.provider not in ("auto", "gemini", "groq", "openai", "anthropic"):
        raise HTTPException(status_code=400, detail="Fournisseur inconnu.")
    if req.base_url and not req.base_url.startswith("https://"):
        raise HTTPException(status_code=400, detail="L'adresse du service doit commencer par https://")
    settings_store.set_online_config(req.provider, req.model[:80], req.base_url[:300])
    return online_config_get()


@app.post("/api/online-solve")
def online_solve(req: OnlineRequest):
    try:
        corr = online_mod.ask_online(req.problem, req.level)
    except InputError as e:
        raise HTTPException(status_code=400, detail=str(e))
    out = correction_to_dict(corr)
    out["online"] = True
    return out


@app.post("/api/online-photo")
async def online_photo(image: UploadFile = File(...), note: str = "", level: str = ""):
    """Photo d'exercices envoyée directement à l'assistant en ligne (lecture + résolution de TOUTE la page :
    manuscrit, problèmes rédigés, démonstrations). Réponse étiquetée « non vérifiée »."""
    import base64
    content = await image.read()
    if len(content) > online_mod.MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image trop volumineuse (5 Mo maximum pour le mode en ligne).")
    ctype = image.content_type or "image/png"
    try:
        corr = online_mod.ask_online(note, level, image_b64=base64.b64encode(content).decode("ascii"), image_type=ctype)
    except InputError as e:
        raise HTTPException(status_code=400, detail=str(e))
    out = correction_to_dict(corr)
    out["online"] = True
    return out



@app.post("/api/photo-ai-solve")
async def photo_ai_solve(image: UploadFile = File(...)):
    """Manuscrit / photo difficile : l'assistant TRANSCRIT seulement (texte des énoncés), puis le moteur local
    résout chaque question : les réponses de calcul sont donc VÉRIFIÉES. Les questions que le moteur ne sait pas
    traiter restent marquées « à traiter autrement » (assistant en ligne)."""
    import base64
    content = await image.read()
    if len(content) > online_mod.MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image trop volumineuse (5 Mo maximum pour le mode en ligne).")
    try:
        text = online_mod.transcribe_image(base64.b64encode(content).decode("ascii"), image.content_type or "image/png")
    except InputError as e:
        raise HTTPException(status_code=400, detail=str(e))
    from starlette.concurrency import run_in_threadpool
    res = await run_in_threadpool(solve_statement, text)
    res["ocr"] = {"text": text, "confidence": 100, "variant": "assistant", "fractions": 0}
    return res


@app.get("/api/thermodynamics-examples")
def thermodynamics_examples():
    return [
        {"title": "Chauffer 500g d'eau (20→100°C)", "mode": "sensible", "mass": "500", "specific_heat": "4.18", "t_initial": "20", "t_final": "100"},
        {"title": "Refroidir 200g d'eau (80→20°C)", "mode": "sensible", "mass": "200", "specific_heat": "4.18", "t_initial": "80", "t_final": "20"},
        {"title": "Vaporiser 100g d'eau", "mode": "latente", "mass": "100", "latent_heat": "2257"},
    ]


@app.get("/api/stoichiometry-examples")
def stoichiometry_examples():
    return [
        {"title": "Combustion du méthane (16g CH4)", "equation_str": "CH4 + O2 -> CO2 + H2O", "known_compound": "CH4", "amount": "16", "amount_type": "g"},
        {"title": "Formation de l'eau (2 mol H2)", "equation_str": "H2 + O2 -> H2O", "known_compound": "H2", "amount": "2", "amount_type": "mol"},
    ]


@app.get("/api/optics-examples")
def optics_examples():
    return [
        {"title": "Image réelle (objet loin)", "f": "10", "OA": "-30"},
        {"title": "Loupe (objet proche)", "f": "10", "OA": "-5"},
    ]


@app.get("/api/kinematics-examples")
def kinematics_examples():
    return [
        {"title": "Freinage (décélération)", "x0": "0", "v0": "20", "a": "-2", "t": "3"},
        {"title": "Accélération depuis l'arrêt", "x0": "0", "v0": "0", "a": "2", "t": "5"},
        {"title": "Chute libre (g=9.8)", "x0": "0", "v0": "0", "a": "9.8", "t": "2"},
    ]


@app.get("/api/circuit-examples")
def circuit_examples():
    return [
        {"title": "3 résistances en série", "resistances": ["10", "20", "30"], "topology": "série", "voltage": "12"},
        {"title": "3 résistances en parallèle", "resistances": ["10", "20", "30"], "topology": "parallèle", "voltage": "12"},
    ]


@app.get("/api/chemistry-examples")
def chemistry_examples():
    return [
        {"title": "Formation de l'eau", "equation_str": "H2 + O2 -> H2O"},
        {"title": "Combustion du méthane", "equation_str": "CH4 + O2 -> CO2 + H2O"},
        {"title": "Oxydation de l'aluminium", "equation_str": "Al + O2 -> Al2O3"},
        {"title": "Réduction de l'oxyde de fer", "equation_str": "Fe2O3 + CO -> Fe + CO2"},
    ]


@app.get("/api/geometry-examples")
def geometry_examples():
    return [
        {"title": "Triangle rectangle en A", "A": [0, 0], "B": [1, 0], "C": [0, 1]},
        {"title": "Points alignés", "A": [0, 0], "B": [1, 1], "C": [2, 2]},
        {"title": "Distance/milieu simple", "A": [1, 2], "B": [4, 6], "C": None},
    ]


@app.get("/api/matrix-examples")
def matrix_examples():
    return [
        {"title": "2×2 inversible", "rows": [["1", "2"], ["3", "4"]]},
        {"title": "3×3 singulière", "rows": [["1", "0", "0"], ["0", "1", "0"], ["0", "0", "0"]]},
    ]


@app.get("/api/complex-examples")
def complex_examples():
    return [
        {"title": "1 + i (angle remarquable)", "z_str": "1 + I"},
        {"title": "3 + 4i", "z_str": "3 + 4*I"},
        {"title": "-1 - i√3", "z_str": "-1 - I*sqrt(3)"},
    ]


@app.get("/api/binomial-examples")
def binomial_examples():
    return [
        {"title": "B(5, 1/3), k=2", "n": 5, "p_str": "1/3", "k": 2},
        {"title": "B(10, 0.2), k=3", "n": 10, "p_str": "0.2", "k": 3},
        {"title": "B(6, 0.4), k=3", "n": 6, "p_str": "0.4", "k": 3},
    ]


@app.get("/api/sequence-examples")
def sequence_examples():
    return [
        {"title": "Arithmétique", "first_term_str": "2", "recurrence_str": "u + 3"},
        {"title": "Géométrique (convergente)", "first_term_str": "10", "recurrence_str": "0.5*u"},
        {"title": "Géométrique (divergente)", "first_term_str": "3", "recurrence_str": "2*u"},
        {"title": "Arithmético-géométrique", "first_term_str": "1", "recurrence_str": "2*u + 3"},
    ]


@app.get("/api/system-examples")
def system_examples():
    raw = [
        {"title": "Solution unique (2 inconnues)", "equations": ["2*x + y = 5", "x - y = 1"]},
        {"title": "Aucune solution", "equations": ["2*x + y = 5", "2*x + y = 3"]},
        {"title": "Infinité de solutions", "equations": ["2*x + y = 5", "4*x + 2*y = 10"]},
        {"title": "3 inconnues (x, y, z)", "equations": ["x + y + z = 6", "2*x - y + z = 3", "x - y - z = -4"]},
    ]
    for e in raw:
        e["displays"] = [to_display(eq) for eq in e["equations"]]
    return raw


@app.get("/api/integral-examples")
def integral_examples():
    raw = [
        {"title": "Primitive d'un polynôme", "function_str": "x**2 + 3*x", "a_str": "", "b_str": ""},
        {"title": "Primitive avec exp/log", "function_str": "exp(x) + 1/x", "a_str": "", "b_str": ""},
        {"title": "Aire sous x² sur [0, 3]", "function_str": "x**2", "a_str": "0", "b_str": "3"},
        {"title": "Aire avec sinus sur [0, π]", "function_str": "sin(x)", "a_str": "0", "b_str": "pi"},
    ]
    for e in raw:
        e["display"] = to_display(e["function_str"])
    return raw


@app.get("/api/inequality-examples")
def inequality_examples():
    raw = [
        {"title": "Linéaire", "inequality_str": "2*x - 4 > 0"},
        {"title": "Quadratique (Δ > 0)", "inequality_str": "x**2 - 5*x + 6 > 0"},
        {"title": "Quadratique (Δ = 0)", "inequality_str": "x**2 - 4*x + 4 <= 0"},
        {"title": "Quadratique (Δ < 0)", "inequality_str": "x**2 + x + 1 > 0"},
        {"title": "Avec racine carrée", "inequality_str": "sqrt(x + 1) < x - 1"},
    ]
    for e in raw:
        e["display"] = to_display(e["inequality_str"])
    return raw


@app.get("/api/equation-examples")
def equation_examples():
    raw = [
        {"title": "Linéaire", "equation_str": "2*x + 4 = 0"},
        {"title": "Quadratique (Δ > 0)", "equation_str": "x**2 - 5*x + 6 = 0"},
        {"title": "Quadratique (Δ = 0)", "equation_str": "x**2 - 4*x + 4 = 0"},
        {"title": "Quadratique (Δ < 0)", "equation_str": "x**2 + x + 1 = 0"},
        {"title": "Degré 3", "equation_str": "x**3 - 8 = 0"},
        {"title": "Avec racine carrée", "equation_str": "sqrt(2*x + 1) = x - 1"},
        {"title": "Avec racine cubique", "equation_str": "x**(1/3) = 2"},
    ]
    for e in raw:
        e["display"] = to_display(e["equation_str"])
    return raw


@app.get("/api/examples")
def examples():
    """Quelques fonctions prêtes à l'emploi pour tester rapidement le front."""
    raw = [
        {"title": "Polynôme du 3e degré", "function_str": "x**3 - 3*x + 2"},
        {"title": "Fraction rationnelle", "function_str": "(2*x + 1)/(x - 1)"},
        {"title": "Fonction paire", "function_str": "x**4 - 2*x**2"},
        {"title": "Exponentielle", "function_str": "exp(x) - 2"},
        {"title": "Logarithme", "function_str": "log(x)"},
        {"title": "Trigonométrique (sinus)", "function_str": "sin(x)"},
        {"title": "Valeur absolue", "function_str": "Abs(x - 2)"},
        {"title": "Racine carrée au numérateur", "function_str": "sqrt(x)/(x - 1)"},
        {"title": "Racine carrée au dénominateur", "function_str": "1/sqrt(x - 2)"},
        {"title": "Fonction par morceaux", "function_str": "Piecewise((x**2, x < 1), (2*x - 1, True))"},
    ]
    for e in raw:
        e["display"] = to_display(e["function_str"])
    return raw


class HistoryEntryRequest(BaseModel):
    exercise_type: str
    exercise_type_label: str
    title: str
    summary: str
    payload: dict
    score: Optional[int] = None
    score_max: Optional[int] = None


@app.post("/api/history")
def save_history_entry(req: HistoryEntryRequest):
    """Enregistre une correction dans l'historique local (SQLite). Appelé
    automatiquement par le frontend après chaque correction affichée."""
    entry_id = history_store.save_entry(
        exercise_type=req.exercise_type,
        exercise_type_label=req.exercise_type_label,
        title=req.title,
        summary=req.summary,
        payload=req.payload,
        score=req.score,
        score_max=req.score_max,
    )
    return {"id": entry_id}


@app.get("/api/history")
def list_history(limit: int = 200):
    return {"entries": history_store.list_entries(limit=limit)}


@app.get("/api/history/{entry_id}")
def get_history_entry(entry_id: int):
    entry = history_store.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Entrée d'historique introuvable.")
    return entry


@app.delete("/api/history/{entry_id}")
def delete_history_entry(entry_id: int):
    deleted = history_store.delete_entry(entry_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Entrée d'historique introuvable.")
    return {"deleted": True}


@app.delete("/api/history")
def clear_history():
    count = history_store.clear_all()
    return {"deleted_count": count}


# IMPORTANT : ce mount doit rester la toute dernière ligne du fichier. StaticFiles
# capte "/" et tout ce qui n'est pas déjà une route déclarée au-dessus — le déclarer
# avant les routes /api/... les rendrait inaccessibles (FastAPI/Starlette résout
# dans l'ordre de déclaration). Grâce à ça, une seule commande (`uvicorn app:app`)
# suffit : ouvrir http://localhost:8000 sert directement le frontend.
_frontend_dir = Path(__file__).parent / "frontend"
@app.post("/api/import-document-ai")
async def import_document_ai(file: UploadFile = File(...)):
    """Manuscrit / photo difficile : l'assistant transcrit, puis le même découpage et la même correction locale que
    pour un document imprimé."""
    import base64
    content = await file.read()
    if len(content) > online_mod.MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image trop volumineuse (5 Mo maximum pour le mode en ligne).")
    try:
        text = online_mod.transcribe_image(base64.b64encode(content).decode("ascii"), file.content_type or "image/jpeg")
    except InputError as e:
        raise HTTPException(status_code=400, detail=str(e))
    from starlette.concurrency import run_in_threadpool
    seg = await run_in_threadpool(lambda: run_isolated(_task_segment, text.splitlines(), False))
    return {"extraction": {"kind": "image", "pages": 1, "needs_ocr": False, "n_lines": len(text.splitlines()),
                           "warnings": ["Texte transcrit par l'assistant (écriture manuscrite comprise) : relisez avant de corriger."]},
            "segmentation": seg, "text": text}


app.mount("/", StaticFiles(directory=str(_frontend_dir), html=True), name="frontend")

