"""
Rendu d'une chaîne LaTeX (telle que produite par SymPy dans les Step du moteur)
en image PNG, via matplotlib mathtext — pas de dépendance à une installation LaTeX
complète (non disponible/inutile ici), donc pas de couverture à 100% de LaTeX, mais
large sur les besoins réels du projet (fractions, exposants, racines, sommes, etc.).

Repli honnête : si mathtext ne sait pas interpréter une commande, on retente en
« nettoyant » les commandes les plus exotiques (\\text, \\mathbb, \\varnothing, \\iff,
...) plutôt que de faire planter tout l'export PDF pour une seule formule.
"""
import re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm

_SIMPLIFICATIONS = [
    (r"\\text\{([^}]*)\}", r"\\mathrm{\1}"),   # \text{...} -> \mathrm{...} (mathtext ne supporte pas \text)
    (r"\\mathbb\{R\}", "R"),                     # pas de police blackboard bold dans mathtext
    (r"\\varnothing", r"\\emptyset"),
    (r"\\iff", r"\\Leftrightarrow"),
    (r"\\qquad", r"\\quad"),
]


def _clean_for_mathtext(latex_str: str) -> str:
    cleaned = latex_str
    for pattern, repl in _SIMPLIFICATIONS:
        cleaned = re.sub(pattern, repl, cleaned)
    return cleaned


_EXTRA_SIMPLIFICATIONS = [
    (r"\\ge(?![a-zA-Z])", r"\\geq"),
    (r"\\le(?![a-zA-Z])", r"\\leq"),
    (r"\\pmod\{([^}]*)\}", r"\\ (\\mathrm{mod}\\ \1)"),
    (r"\\widehat\{([^}]*)\}", r"\\hat{\1}"),
    (r"\\mathrm\{\s*\}", ""),
    (r"\\operatorname\{([^}]*)\}", r"\\mathrm{\1}"),
    (r"\\(?:dfrac|tfrac)", r"\\frac"),
    (r"\\xrightarrow\{[^}]*\}", r"\\rightarrow"),
    (r"\\(?:left|right)\.", ""),
    (r"\\;", r"\\ "),
    (r"\\:", r"\\ "),
    (r"\\Bigl|\\Bigr", ""),
]
_ENV = re.compile(r"\\begin\{(array|aligned|cases|pmatrix|matrix|bmatrix)\}(?:\{[^}]*\})?(.*?)\\end\{\1\}", re.S)


def _strip_boxed(s: str) -> str:
    while "\\boxed{" in s:
        i = s.index("\\boxed{")
        j, depth = i + 7, 1
        while j < len(s) and depth:
            depth += {"{": 1, "}": -1}.get(s[j], 0)
            j += 1
        s = s[:i] + s[i + 7:j - 1] + s[j:]
    return s


def _text_to_mathrm(m) -> str:
    raw = m.group(1)
    inner = raw.strip().replace(" ", "\\ ")
    lead = "\\ " if raw[:1] == " " else ""
    trail = "\\ " if raw[-1:] == " " else ""
    return lead + ("\\mathrm{" + inner + "}" if inner else "") + trail


def _tidy(cell: str) -> str:
    cell = cell.strip()
    cell = re.sub(r"\\text\{([^{}]*)\}", _text_to_mathrm, cell)
    for pat, rep in _EXTRA_SIMPLIFICATIONS:
        cell = re.sub(pat, rep, cell)
    return _clean_for_mathtext(cell)


def _render_grid(rows, output_path, fontsize, kind, vlines=False):
    """Rend un tableau (array/aligned/cases/matrice) cellule par cellule avec matplotlib."""
    fig = plt.figure(figsize=(0.1, 0.1))
    renderer = fig.canvas.get_renderer()
    cells = []
    hlines = set()
    ri = 0
    for raw in rows:
        raw = raw.strip()
        has_hline = raw.startswith("\\hline")
        raw = raw.replace("\\hline", "").strip()
        if has_hline:
            hlines.add(ri)
        if not raw and has_hline:
            continue
        cells.append([_tidy(c) for c in raw.split("&")])
        ri += 1
    ncol = max(len(r) for r in cells)
    texts, widths, heights = [], [0.0] * ncol, []
    for r in cells:
        row_t, h = [], 0.0
        for ci in range(ncol):
            c = r[ci] if ci < len(r) else ""
            try:
                t = fig.text(0, 0, f"${c}$" if c else " ", fontsize=fontsize, color="#1B2A45")
                bb = t.get_window_extent(renderer)
            except Exception:
                t = fig.text(0, 0, re.sub(r"\\[a-zA-Z]+", " ", c), fontsize=fontsize, color="#1B2A45")
                bb = t.get_window_extent(renderer)
            widths[ci] = max(widths[ci], bb.width)
            h = max(h, bb.height)
            row_t.append(t)
        texts.append(row_t)
        heights.append(h)
    pad_x, pad_y = fontsize * 1.1, fontsize * 0.55
    total_w = sum(widths) + pad_x * (ncol + 1)
    total_h = sum(heights) + pad_y * (len(heights) + 1)
    fig.set_size_inches(total_w / fig.dpi, total_h / fig.dpi)
    y = total_h - pad_y
    ys = []
    for ri_, h in enumerate(heights):
        y -= h
        ys.append(y)
        x = pad_x
        for ci, t in enumerate(texts[ri_]):
            align_center = kind == "array" or kind.endswith("matrix")
            cx = x + (widths[ci] / 2 if align_center else (widths[ci] if (kind == "aligned" and ci == 0 and ncol > 1) else 0))
            ha = "center" if align_center else ("right" if (kind == "aligned" and ci == 0 and ncol > 1) else "left")
            t.set_position((cx / fig.dpi / (total_w / fig.dpi), y / total_h))
            t.set_ha(ha)
            t.set_transform(fig.transFigure)
            x += widths[ci] + pad_x
        y -= pad_y
    if kind == "array":
        for r_idx in hlines:
            if 0 < r_idx <= len(ys):
                yy = (ys[r_idx - 1] - pad_y / 2) / total_h
                fig.add_artist(plt.Line2D([0.01, 0.99], [yy, yy], color="#1B2A45", lw=0.8, transform=fig.transFigure))
        if vlines and ncol > 1:
            xx = (pad_x + widths[0] + pad_x / 2) / total_w
            fig.add_artist(plt.Line2D([xx, xx], [0.02, 0.98], color="#1B2A45", lw=0.8, transform=fig.transFigure))
    if kind == "cases":
        fig.text(0.0, 0.5, "{", fontsize=fontsize * max(1.2, len(heights) * 0.9), va="center", color="#1B2A45")
    fig.savefig(output_path, bbox_inches="tight", dpi=200, transparent=True, pad_inches=0.06)
    plt.close(fig)


def _flatten_envs(s: str) -> str:
    """Environnement au milieu d'une formule (préfixe/suffixe présents) : on l'aplatit en ligne,
    ex. « \\vec u \\begin{pmatrix}1\\\\2\\end{pmatrix} » -> « \\vec u (1\\ ;\\ 2) »."""
    def repl(m):
        kind, body = m.group(1), m.group(2)
        rows = [r.replace("\\hline", "").strip() for r in re.split(r"\\\\(?![a-zA-Z])", body) if r.strip()]
        rows = [r.replace("&", "\\ ") for r in rows]
        if kind.endswith("matrix"):
            return "(" + "\\ ;\\ ".join(rows) + ")"
        return "\\ ;\\ ".join(rows)
    return _ENV.sub(repl, s)


def _try_environment(latex_str: str, output_path: str, fontsize: int) -> bool:
    s = _strip_boxed(latex_str)
    m = _ENV.search(s)
    if not m:
        return False
    if s[:m.start()].strip() or s[m.end():].strip():
        return False  # environnement partiel : géré par aplatissement (voir render_latex_to_png)
    kind, body = m.group(1), m.group(2)
    # tableau complet uniquement si l'environnement occupe toute la formule ; sinon on garde
    # le préfixe/suffixe en texte (ex. « \vec u \begin{pmatrix}..\end{pmatrix} »)
    rows = [r for r in re.split(r"\\\\(?![a-zA-Z])", body) if r.strip()]
    if not rows:
        return False
    try:
        spec = re.match(r"\\begin\{array\}\{([^}]*)\}", s[m.start():]) if kind == "array" else None
        _render_grid(rows, output_path, fontsize, kind, vlines=bool(spec and "|" in spec.group(1)))
        return True
    except Exception:
        plt.close("all")
        return False


def render_latex_to_png(latex_str: str, output_path: str, fontsize: int = 15) -> bool:
    """Rend une formule LaTeX en PNG à fond transparent. Renvoie True si le rendu
    mathématique a réussi, False si on est retombé sur un rendu texte brut (dans
    les deux cas un fichier PNG utilisable est produit — jamais d'exception levée
    vers l'appelant, l'export PDF ne doit jamais planter pour une formule)."""
    latex_str = _strip_boxed(latex_str)
    if "\\begin{" in latex_str:
        if _try_environment(latex_str, output_path, fontsize):
            return True
        latex_str = _flatten_envs(latex_str)
    if "\\begin{" not in latex_str and "\\\\" in latex_str:
        rows = [r for r in re.split(r"\\\\(?![a-zA-Z])", latex_str) if r.strip()]
        if len(rows) > 1:
            try:
                _render_grid(rows, output_path, fontsize, "lines")
                return True
            except Exception:
                plt.close("all")
    latex_str = _tidy(latex_str)
    for candidate in (latex_str, _clean_for_mathtext(latex_str)):
        try:
            fig = plt.figure(figsize=(0.1, 0.1))
            fig.text(0, 0, f"${candidate}$", fontsize=fontsize, color="#1B2A45")
            fig.savefig(output_path, bbox_inches="tight", dpi=200, transparent=True, pad_inches=0.05)
            plt.close(fig)
            return True
        except Exception:
            plt.close("all")
            continue

    # dernier repli : texte brut sans rendu mathématique (retire les commandes LaTeX
    # de façon grossière), pour ne jamais faire échouer l'export entier
    plain = re.sub(r"\\[a-zA-Z]+", " ", latex_str).replace("{", "").replace("}", "")
    fig = plt.figure(figsize=(0.1, 0.1))
    fig.text(0, 0, plain, fontsize=fontsize, color="#1B2A45")
    fig.savefig(output_path, bbox_inches="tight", dpi=200, transparent=True, pad_inches=0.05)
    plt.close(fig)
    return False
