"""
Représentations graphiques des solveurs « pro ».

Chaque fonction reçoit les paramètres saisis (comme le solveur) et renvoie une description JSON
neutre : {"title", "equal", "traces": [{"kind", "x", "y", "name", "labels", "color", "dash"}]}.
Le navigateur la traduit en graphique Plotly avec les couleurs du thème courant (clair/sombre).
Un échec de tracé ne doit JAMAIS empêcher d'afficher la correction : `build_figure` renvoie None.
"""
from __future__ import annotations

import math
import re
from typing import Callable, Dict, List, Optional

import sympy as sp

from .pro_common import P, num, num_list, vec, x as X, y as Y


def _f(v) -> float:
    return float(sp.N(v))


def _trace(kind: str, xs, ys, name: str = "", labels: Optional[List[str]] = None, color: str = "ink", dash: str = "") -> dict:
    return {"kind": kind, "x": [round(_f(a), 6) for a in xs], "y": [round(_f(b), 6) for b in ys],
            "name": name, "labels": labels or [], "color": color, "dash": dash}


def _pts(points, labels=None, name="", color="ink") -> dict:
    return _trace("points", [p[0] for p in points], [p[1] for p in points], name, labels, color)


def _poly(points, name="", color="ink", close=True) -> dict:
    pts = list(points) + ([points[0]] if close else [])
    return _trace("line", [p[0] for p in pts], [p[1] for p in pts], name, color=color)


def _circle(cx, cy, r, name="", color="ink", dash="") -> dict:
    cx, cy, r = _f(cx), _f(cy), _f(r)
    ts = [2 * math.pi * k / 120 for k in range(121)]
    return _trace("line", [cx + r * math.cos(t) for t in ts], [cy + r * math.sin(t) for t in ts], name, color=color, dash=dash)


def _bbox(points, pad=0.35):
    xs = [_f(p[0]) for p in points]
    ys = [_f(p[1]) for p in points]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    dx, dy = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
    return x0 - pad * dx, x1 + pad * dx, y0 - pad * dy, y1 + pad * dy


def _line_abc(a, b, c, box, name="", color="soft", dash="") -> dict:
    """Droite ax + by + c = 0 tracée dans la fenêtre box = (x0, x1, y0, y1)."""
    x0, x1, y0, y1 = box
    a, b, c = _f(a), _f(b), _f(c)
    if abs(b) > 1e-12:
        return _trace("line", [x0, x1], [(-c - a * x0) / b, (-c - a * x1) / b], name, color=color, dash=dash)
    xv = -c / a
    return _trace("line", [xv, xv], [y0, y1], name, color=color, dash=dash)


def _line_from_text(txt: str):
    l, r = (txt.split("=") + ["0"])[:2]
    g = sp.Poly(sp.expand(P(l) - P(r)), X, Y)
    return g.coeff_monomial(X), g.coeff_monomial(Y), g.coeff_monomial(1)


def _fig(title: str, traces: List[dict], equal: bool = True, xlabel: str = "", ylabel: str = "") -> dict:
    return {"title": title, "equal": equal, "traces": traces, "xlabel": xlabel, "ylabel": ylabel}


# ----------------------------------------------------------------------------- géométrie

def fig_circle(p):
    mode = p["mode"]
    if mode == "centre et rayon":
        O, R = vec(p["d1"], 2), num(p["d2"])
    elif mode == "diamètre":
        A, B = vec(p["d1"], 2), vec(p["d2"], 2)
        O = ((A[0] + B[0]) / 2, (A[1] + B[1]) / 2)
        R = sp.sqrt((A[0] - B[0]) ** 2 + (A[1] - B[1]) ** 2) / 2
    elif mode == "trois points":
        A, B, C = vec(p["d1"], 2), vec(p["d2"], 2), vec(p["d3"], 2)
        a, b = sp.symbols("a b")
        s = sp.solve([(a - A[0]) ** 2 + (b - A[1]) ** 2 - (a - B[0]) ** 2 - (b - B[1]) ** 2,
                      (a - A[0]) ** 2 + (b - A[1]) ** 2 - (a - C[0]) ** 2 - (b - C[1]) ** 2], [a, b], dict=True)[0]
        O = (s[a], s[b])
        R = sp.sqrt((O[0] - A[0]) ** 2 + (O[1] - A[1]) ** 2)
    else:
        poly = sp.Poly(sp.expand(P(p["d1"].split("=")[0]) - (P(p["d1"].split("=")[1]) if "=" in p["d1"] else 0)), X, Y)
        k = poly.coeff_monomial(X ** 2)
        O = (-poly.coeff_monomial(X) / (2 * k), -poly.coeff_monomial(Y) / (2 * k))
        R = sp.sqrt(O[0] ** 2 + O[1] ** 2 - poly.coeff_monomial(1) / k)
    traces = [_circle(O[0], O[1], R, "Cercle"), _pts([O], ["Ω"], "Centre", "red")]
    r = _f(R)
    box = (_f(O[0]) - 1.6 * r, _f(O[0]) + 1.6 * r, _f(O[1]) - 1.6 * r, _f(O[1]) + 1.6 * r)
    if mode in ("trois points", "diamètre"):
        pts = [vec(p[k], 2) for k in ("d1", "d2", "d3") if p.get(k, "").strip() and k != "d3" or (k == "d3" and mode == "trois points")]
        traces.append(_pts(pts, list("ABC")[:len(pts)], "Points", "green"))
    if p.get("line", "").strip():
        a, b, c = _line_from_text(p["line"])
        traces.append(_line_abc(a, b, c, box, "Droite", "gold"))
        # points d'intersection
        sols = sp.solve([(X - O[0]) ** 2 + (Y - O[1]) ** 2 - R ** 2, a * X + b * Y + c], [X, Y], dict=True)
        real = [(s[X], s[Y]) for s in sols if all(getattr(v, "is_real", False) for v in s.values())]
        if real:
            traces.append(_pts(real, [], "Intersection", "green"))
    return _fig("Cercle", traces)


def fig_triangle(p):
    A, B, C = vec(p["A"], 2), vec(p["B"], 2), vec(p["C"], 2)
    G = ((A[0] + B[0] + C[0]) / 3, (A[1] + B[1] + C[1]) / 3)
    cx, cy = sp.symbols("cx cy")
    s = sp.solve([(cx - A[0]) ** 2 + (cy - A[1]) ** 2 - (cx - B[0]) ** 2 - (cy - B[1]) ** 2,
                  (cx - A[0]) ** 2 + (cy - A[1]) ** 2 - (cx - C[0]) ** 2 - (cy - C[1]) ** 2], [cx, cy], dict=True)[0]
    O = (s[cx], s[cy])
    R = sp.sqrt((O[0] - A[0]) ** 2 + (O[1] - A[1]) ** 2)
    return _fig("Triangle ABC", [_circle(O[0], O[1], R, "Cercle circonscrit", "soft", "dash"), _poly([A, B, C], "ABC"),
                                 _pts([A, B, C], ["A", "B", "C"], "Sommets", "red"), _pts([G], ["G"], "Centre de gravité", "green"),
                                 _pts([O], ["O"], "Centre du cercle circonscrit", "gold")])


def fig_quadrilateral(p):
    A, B, C, D = (vec(p[k], 2) for k in "ABCD")
    return _fig("Quadrilatère ABCD", [_poly([A, B, C, D], "ABCD"), _trace("line", [A[0], C[0]], [A[1], C[1]], "[AC]", color="soft", dash="dash"),
                                      _trace("line", [B[0], D[0]], [B[1], D[1]], "[BD]", color="soft", dash="dash"),
                                      _pts([A, B, C, D], list("ABCD"), "Sommets", "red")])


def fig_lines(p):
    mode = p["mode"]
    if mode == "équation par deux points":
        A, B = vec(p["a"], 2), vec(p["b"], 2)
        box = _bbox([A, B], 0.8)
        a, b, c = A[1] - B[1], B[0] - A[0], A[0] * B[1] - B[0] * A[1]
        return _fig("Droite (AB)", [_line_abc(a, b, c, box, "(AB)", "ink"), _pts([A, B], ["A", "B"], "Points", "red")])
    if mode == "intersection de deux droites":
        l1, l2 = _line_from_text(p["a"]), _line_from_text(p["b"])
        sol = sp.solve([l1[0] * X + l1[1] * Y + l1[2], l2[0] * X + l2[1] * Y + l2[2]], [X, Y], dict=True)
        pts = [(sol[0][X], sol[0][Y])] if sol and len(sol[0]) == 2 else []
        box = _bbox(pts + [(-5, -5), (5, 5)], 0.2) if pts else (-6, 6, -6, 6)
        tr = [_line_abc(*l1, box, "(d₁)", "ink"), _line_abc(*l2, box, "(d₂)", "gold")]
        if pts:
            tr.append(_pts(pts, ["I"], "Intersection", "red"))
        return _fig("Intersection", tr)
    M = vec(p["a"], 2) if mode == "distance point–droite" else vec(p["b"], 2)
    l = _line_from_text(p["b"] if mode == "distance point–droite" else p["a"])
    a, b, c = l
    foot_t = -(a * M[0] + b * M[1] + c) / (a ** 2 + b ** 2)
    H = (M[0] + a * foot_t, M[1] + b * foot_t)
    box = _bbox([M, H, (0, 0)], 0.9)
    tr = [_line_abc(a, b, c, box, "(d)", "ink"), _pts([M], ["M"], "Point", "red")]
    if mode == "distance point–droite":
        tr += [_trace("line", [M[0], H[0]], [M[1], H[1]], "Distance", color="gold", dash="dash"), _pts([H], ["H"], "Projeté", "green")]
    else:
        tr.append(_line_abc(-b, a, -(-b * M[0] + a * M[1]), box, "Perpendiculaire", "gold"))
    return _fig("Droites", tr)


def fig_vectors(p):
    u, v = vec(p["u"]), vec(p["v"])
    if len(u) != 2 or len(v) != 2:
        return None
    s = (u[0] + v[0], u[1] + v[1])
    tr = []
    for vv, nm, col in ((u, "u", "ink"), (v, "v", "red"), (s, "u+v", "green")):
        tr.append(_trace("line", [0, vv[0]], [0, vv[1]], nm, color=col))
        tr.append(_pts([vv], [nm], nm, col))
    tr.append(_trace("line", [u[0], s[0]], [u[1], s[1]], "", color="soft", dash="dot"))
    tr.append(_trace("line", [v[0], s[0]], [v[1], s[1]], "", color="soft", dash="dot"))
    return _fig("Vecteurs (parallélogramme de la somme)", tr)


def fig_barycentre(p):
    rows = [vec(l) for l in p["pts"].splitlines() if l.strip()]
    if len(rows[0]) != 3:
        return None
    W = sum(r[2] for r in rows)
    G = (sum(r[2] * r[0] for r in rows) / W, sum(r[2] * r[1] for r in rows) / W)
    return _fig("Barycentre", [_pts([(r[0], r[1]) for r in rows], [f"{'ABCDEFGH'[i]} ({r[2]})" for i, r in enumerate(rows)], "Points pondérés", "red"),
                               _pts([G], ["G"], "Barycentre", "green")])


def fig_oriented_angle(p):
    if p["mode"] == "entre deux vecteurs":
        u, v = vec(p["v1"], 2), vec(p["v2"], 2)
        nu, nv = math.hypot(_f(u[0]), _f(u[1])), math.hypot(_f(v[0]), _f(v[1]))
        tr = [_circle(0, 0, 1, "Cercle trigonométrique", "soft"),
              _trace("line", [0, _f(u[0]) / nu], [0, _f(u[1]) / nu], "u", color="ink"), _trace("line", [0, _f(v[0]) / nv], [0, _f(v[1]) / nv], "v", color="red")]
        return _fig("Angle orienté (u⃗, v⃗)", tr)
    th = P(p["v1"]) if p["mode"] == "mesure en radians" else num(p["v1"]) * sp.pi / 180
    t = _f(th)
    t = math.atan2(math.sin(t), math.cos(t))          # mesure principale : on dessine ]-π ; π], pas 7 tours
    arc = [t * k / 60 for k in range(61)]
    tr = [_circle(0, 0, 1, "Cercle trigonométrique", "soft"), _trace("line", [-1.2, 1.2], [0, 0], "", color="soft"), _trace("line", [0, 0], [-1.2, 1.2], "", color="soft"),
          _trace("line", [0, math.cos(t)], [0, math.sin(t)], "Angle", color="red"),
          _trace("line", [0.3 * math.cos(a) for a in arc], [0.3 * math.sin(a) for a in arc], "Rotation", color="gold"),
          _pts([(math.cos(t), math.sin(t))], ["M"], "M", "red")]
    return _fig("Angle sur le cercle trigonométrique", tr)


# ----------------------------------------------------------------------------- physique, stats

def fig_projectile(p):
    v0, th, h0, g = num(p["v0"]), num(p["angle"]), num(p["h0"]), num(p["g"])
    a = _f(th) * math.pi / 180
    vx, vy, h, gg = _f(v0) * math.cos(a), _f(v0) * math.sin(a), _f(h0), _f(g)
    tf = (vy + math.sqrt(vy * vy + 2 * gg * h)) / gg
    ts = [tf * k / 80 for k in range(81)]
    xs = [vx * t for t in ts]
    ys = [h + vy * t - 0.5 * gg * t * t for t in ts]
    ts_top = vy / gg
    top = (vx * ts_top, h + vy * ts_top - 0.5 * gg * ts_top ** 2)
    return _fig("Trajectoire", [_trace("line", xs, ys, "Trajectoire", color="ink"), _trace("line", [0, xs[-1] * 1.05], [0, 0], "Sol", color="soft"),
                                _pts([top], ["sommet"], "Flèche", "green"), _pts([(xs[-1], 0)], ["impact"], "Impact", "red")],
                equal=True, xlabel="x (m)", ylabel="y (m)")


def fig_regression(p):
    X_, Y_ = num_list(p["xs"]), num_list(p["ys"])
    n = len(X_)
    mx, my = sum(X_) / n, sum(Y_) / n
    a = sum((u - mx) * (w - my) for u, w in zip(X_, Y_)) / sum((u - mx) ** 2 for u in X_)
    b = my - a * mx
    x0, x1 = min(_f(v) for v in X_), max(_f(v) for v in X_)
    ext = (x1 - x0) * 0.1 or 1
    return _fig("Nuage de points et droite de régression", [_pts(list(zip(X_, Y_)), [], "Données", "red"),
                                                              _trace("line", [x0 - ext, x1 + ext], [_f(a * (x0 - ext) + b), _f(a * (x1 + ext) + b)], "y = ax + b", color="ink"),
                                                              _pts([(mx, my)], ["G"], "Point moyen", "green")], equal=False)


def fig_rc(p):
    R, C, E = num(p["R"]), num(p["C"]) * sp.Integer(10) ** -6, num(p["E"])
    tau = _f(R * C)
    t0 = _f(num(p["t"]))
    ts = [5 * tau * k / 100 for k in range(101)]
    return _fig("Charge du condensateur uC(t)", [_trace("line", ts, [_f(E) * (1 - math.exp(-t / tau)) for t in ts], "uC(t)", color="ink"),
                                                  _trace("line", [0, 5 * tau], [_f(E), _f(E)], "E", color="soft", dash="dash"),
                                                  _pts([(t0, _f(E) * (1 - math.exp(-t0 / tau)))], ["t"], "Instant", "red"),
                                                  _pts([(tau, _f(E) * (1 - math.exp(-1)))], ["τ (63 %)"], "τ", "green")],
                equal=False, xlabel="t (s)", ylabel="uC (V)")


def fig_kinetics(p):
    v = _f(num(p["val"]))
    k = v if p["mode"].startswith("constante") else math.log(2) / v
    A0, t0 = _f(num(p["A0"])), _f(num(p["t"]))
    th = math.log(2) / k
    ts = [4 * th * i / 100 for i in range(101)]
    return _fig("Décroissance exponentielle", [_trace("line", ts, [A0 * math.exp(-k * t) for t in ts], "[A](t)", color="ink"),
                                               _pts([(th, A0 / 2)], ["t½"], "Demi-vie", "green"), _pts([(t0, A0 * math.exp(-k * t0))], ["t"], "Instant", "red")],
                equal=False, xlabel="t (s)", ylabel="[A]")


def fig_normal(p):
    mu, sg, a, b = (_f(num(p[k])) for k in ("mu", "sigma", "a", "b"))
    xs = [mu - 4 * sg + 8 * sg * i / 160 for i in range(161)]
    pdf = lambda t: math.exp(-0.5 * ((t - mu) / sg) ** 2) / (sg * math.sqrt(2 * math.pi))
    lo, hi = min(a, b), max(a, b)
    sel = [t for t in xs if lo <= t <= hi]
    tr = [_trace("line", xs, [pdf(t) for t in xs], "Densité", color="ink")]
    if sel:
        tr.append(_trace("fill", [lo] + sel + [hi], [0] + [pdf(t) for t in sel] + [0], "P(a ≤ X ≤ b)", color="gold"))
    return _fig("Loi normale", tr, equal=False)


def fig_discrete(p):
    xs, ps = num_list(p["xs"]), num_list(p["ps"])
    return _fig("Loi de probabilité", [_trace("bars", xs, ps, "P(X = x)", color="ink")], equal=False)


def fig_points_basic(p):
    A, B = vec(p["A"]), vec(p["B"])
    if len(A) != 2:
        return None
    tr = [_trace("line", [A[0], B[0]], [A[1], B[1]], "[AB]", color="ink"), _pts([A, B], ["A", "B"], "Points", "red")]
    if p["mode"].startswith("milieu"):
        tr.append(_pts([((A[0] + B[0]) / 2, (A[1] + B[1]) / 2)], ["M"], "Milieu", "green"))
    return _fig("Segment [AB]", tr)


FIGURES: Dict[str, Callable[[dict], Optional[dict]]] = {
    "points_basic": fig_points_basic,
    "circle": fig_circle, "triangle": fig_triangle, "quadrilateral": fig_quadrilateral, "lines": fig_lines, "vectors": fig_vectors,
    "barycentre": fig_barycentre, "oriented_angle": fig_oriented_angle, "projectile": fig_projectile, "regression": fig_regression,
    "rc_circuit": fig_rc, "kinetics": fig_kinetics, "normal_law": fig_normal, "discrete_law": fig_discrete,
}


def build_figure(solver_id: str, params: dict) -> Optional[dict]:
    fn = FIGURES.get(solver_id)
    if not fn:
        return None
    try:
        return fn(params)
    except Exception:  # noqa: BLE001 - un tracé raté ne doit jamais bloquer la correction
        return None
