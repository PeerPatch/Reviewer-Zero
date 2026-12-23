#!/usr/bin/env python3
"""Read-only numerical irregularity checks reproducing ETH Zurich SRI Lab workflows.

Python 3.9+. Offline by default. Uses stdlib with optional numpy and pypdf.
"""

from __future__ import annotations

import argparse
import csv
from decimal import Decimal, InvalidOperation, localcontext
import json
import math
from pathlib import Path
import random
import re
import sys

try:
    import numpy as np
except ImportError:
    np = None

DEFAULT_SEEDS = list(range(0, 101)) + [123, 1234, 2024, 2025, 2026, 2027]


def parse_decimal(text: str) -> Decimal:
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ValueError("invalid numeric value; use plain decimal or scientific notation") from None
    if not value.is_finite() or not -100 <= value.as_tuple().exponent <= 100 or value.adjusted() > 100:
        raise ValueError("non-finite or out-of-range numeric precision")
    return value


def read_csv_columns(path: Path, names: list[str]):
    if len(set(names)) != len(names):
        raise ValueError("column names must be distinct")
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh, strict=True)
        header = next(reader, [])
        if not header or any(not h.strip() for h in header) or len(header) != len(set(header)):
            raise ValueError(f"{path.name}: header row must be non-empty with unique column names")
        for name in names:
            if name not in header:
                raise ValueError(f"{path.name}: column {name!r} not found")
        idx = [header.index(n) for n in names]
        for row_num, row in enumerate(reader, 2):
            if not row:
                row = [""] * len(header)
            if len(row) != len(header):
                raise ValueError(f"{path.name}: row {row_num} column count does not match header")
            yield row_num, [row[j].strip() for j in idx]


def read_all_numeric_columns(path: Path) -> dict[str, list[float]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh, strict=True)
        header = next(reader, [])
        if not header or any(not h.strip() for h in header) or len(header) != len(set(header)):
            raise ValueError(f"{path.name}: header row must be non-empty with unique column names")
        raw_cols: dict[str, list[str]] = {h: [] for h in header}
        for row_num, row in enumerate(reader, 2):
            if not row:
                continue
            if len(row) != len(header):
                raise ValueError(f"{path.name}: row {row_num} column count does not match header")
            for h, cell in zip(header, row):
                raw_cols[h].append(cell.strip())
    numeric: dict[str, list[float]] = {}
    for h, cells in raw_cols.items():
        if not cells:
            continue
        vals: list[float] = []
        ok = True
        for c in cells:
            try:
                v = float(c)
                if not math.isfinite(v):
                    ok = False
                    break
                vals.append(v)
            except ValueError:
                ok = False
                break
        if ok and len(vals) >= 3:
            numeric[h] = vals
    return numeric


def pearson_and_affine(x: list[float], y: list[float]) -> tuple[float, float, float, float]:
    """Return (r, slope, intercept, mae) for linear fit y ≈ slope*x + intercept."""
    n = len(x)
    if n != len(y) or n < 3:
        return 0.0, 0.0, 0.0, float("inf")
    mx = sum(x) / n
    my = sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    if sxx <= 1e-18 or syy <= 1e-18:
        return 0.0, 0.0, 0.0, float("inf")
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    r = sxy / math.sqrt(sxx * syy)
    slope = sxy / sxx
    intercept = my - slope * mx
    mae = sum(abs(b - (slope * a + intercept)) for a, b in zip(x, y)) / n
    return r, slope, intercept, mae


def second_diff(series: list[float]) -> list[float]:
    return [series[i + 2] - 2.0 * series[i + 1] + series[i] for i in range(len(series) - 2)]


def generate_prng_series(family: str, seed: int, length: int) -> list[float]:
    if family == "python_random_gauss":
        rng = random.Random(seed)
        return [rng.gauss(0.0, 1.0) for _ in range(length)]
    if family == "python_random_uniform":
        rng = random.Random(seed)
        return [rng.random() for _ in range(length)]
    if np is None:
        raise ValueError(f"PRNG family {family!r} requires numpy")
    if family == "np_default_rng_normal":
        return np.random.default_rng(seed).standard_normal(length).tolist()
    if family == "np_default_rng_uniform":
        return np.random.default_rng(seed).uniform(0.0, 1.0, length).tolist()
    if family == "np_random_state_normal":
        return np.random.RandomState(seed).randn(length).tolist()
    if family == "np_random_state_uniform":
        return np.random.RandomState(seed).uniform(0.0, 1.0, length).tolist()
    raise ValueError(f"unknown PRNG family: {family}")


def extract_page_figure_labels(page) -> list[str]:
    """Extract candidate Figure N captions from a PDF page for human-readable context."""
    try:
        text = page.extract_text() or ""
    except Exception:
        return []
    labels = []
    for m in re.finditer(r"\b(?:Figure|Fig\.)\s+\d+(?:\s*\([a-zA-Z0-9]\))?\s*[:.]?[^\n]{0,90}", text):
        snippet = " ".join(m.group(0).split())
        if snippet not in labels:
            labels.append(snippet)
    return labels[:4]


def write_offset_comparison_svg(
    out_path: Path,
    title: str,
    obs: np.ndarray,
    pred_match: np.ndarray,
    pred_ctrl: np.ndarray,
    seed: int,
    ctrl_seed: int,
    family: str,
    exact_ratio: str,
    mae_norm: float,
    ctrl_mae_norm: float,
) -> Path:
    """Render a zero-dependency two-panel SVG comparing observed offsets vs. matched seed & control seed."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    w, h = 920, 380
    n = len(obs)
    all_vals = np.concatenate([obs, pred_match, pred_ctrl])
    ymin, ymax = float(np.min(all_vals)), float(np.max(all_vals))
    pad = max((ymax - ymin) * 0.12, 1e-6)
    ymin -= pad
    ymax += pad

    def polyline(vals: np.ndarray, x0: float, y0: float, pw: float, ph: float) -> str:
        pts = []
        for i, v in enumerate(vals):
            x = x0 + (i / max(1, n - 1)) * pw
            y = y0 + ph - ((float(v) - ymin) / (ymax - ymin)) * ph
            pts.append(f"{x:.1f},{y:.1f}")
        return " ".join(pts)

    pw, ph = 390.0, 235.0
    lx0, rx0, y0 = 55.0, 495.0, 82.0
    zero_y = y0 + ph - ((0.0 - ymin) / (ymax - ymin)) * ph
    zero_line_l = f'<line x1="{lx0}" y1="{zero_y:.1f}" x2="{lx0+pw}" y2="{zero_y:.1f}" stroke="#cbd5e1" stroke-dasharray="3,3"/>' if ymin < 0 < ymax else ""
    zero_line_r = f'<line x1="{rx0}" y1="{zero_y:.1f}" x2="{rx0+pw}" y2="{zero_y:.1f}" stroke="#cbd5e1" stroke-dasharray="3,3"/>' if ymin < 0 < ymax else ""

    def esc(s: str) -> str:
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
  <rect width="{w}" height="{h}" fill="#f8fafc"/>
  <text x="28" y="34" font-family="system-ui, -apple-system, sans-serif" font-size="16" font-weight="700" fill="#1e293b">{esc(title)}</text>
  <text x="28" y="54" font-family="system-ui, -apple-system, sans-serif" font-size="12" fill="#475569">Generic Stage-2 PRNG Verification · {esc(family)} · Out-of-sample exact matches: {esc(exact_ratio)}</text>

  <!-- Left panel: Matched seed -->
  <rect x="{lx0}" y="{y0}" width="{pw}" height="{ph}" fill="#ffffff" stroke="#cbd5e1" rx="4"/>
  {zero_line_l}
  <text x="{lx0+10}" y="{y0+18}" font-family="system-ui, sans-serif" font-size="12" font-weight="600" fill="#0f766e">Matched seed={seed} (norm MAE={mae_norm:.2e})</text>
  <polyline fill="none" stroke="#2563eb" stroke-width="2.2" points="{polyline(obs, lx0, y0, pw, ph)}"/>
  <polyline fill="none" stroke="#f97316" stroke-width="2.0" stroke-dasharray="6,4" points="{polyline(pred_match, lx0, y0, pw, ph)}"/>
  <text x="{lx0 + pw/2:.0f}" y="{y0+ph+22}" text-anchor="middle" font-family="system-ui, sans-serif" font-size="11" fill="#64748b">Step index (1..{n})</text>

  <!-- Right panel: Control seed -->
  <rect x="{rx0}" y="{y0}" width="{pw}" height="{ph}" fill="#ffffff" stroke="#cbd5e1" rx="4"/>
  {zero_line_r}
  <text x="{rx0+10}" y="{y0+18}" font-family="system-ui, sans-serif" font-size="12" font-weight="600" fill="#64748b">Control seed={ctrl_seed} (norm MAE={ctrl_mae_norm:.2e})</text>
  <polyline fill="none" stroke="#2563eb" stroke-width="2.2" points="{polyline(obs, rx0, y0, pw, ph)}"/>
  <polyline fill="none" stroke="#94a3b8" stroke-width="1.8" stroke-dasharray="5,4" points="{polyline(pred_ctrl, rx0, y0, pw, ph)}"/>
  <text x="{rx0 + pw/2:.0f}" y="{y0+ph+22}" text-anchor="middle" font-family="system-ui, sans-serif" font-size="11" fill="#64748b">Step index (1..{n})</text>

  <!-- Legend -->
  <line x1="28" y1="{h-22}" x2="54" y2="{h-22}" stroke="#2563eb" stroke-width="2.5"/>
  <text x="60" y="{h-18}" font-family="system-ui, sans-serif" font-size="11" fill="#334155">Observed PDF curve offset</text>
  <line x1="230" y1="{h-22}" x2="256" y2="{h-22}" stroke="#f97316" stroke-width="2.2" stroke-dasharray="6,4"/>
  <text x="262" y="{h-18}" font-family="system-ui, sans-serif" font-size="11" fill="#334155">Reconstructed PRNG (seed={seed})</text>
  <line x1="470" y1="{h-22}" x2="496" y2="{h-22}" stroke="#94a3b8" stroke-width="2.0" stroke-dasharray="5,4"/>
  <text x="502" y="{h-18}" font-family="system-ui, sans-serif" font-size="11" fill="#334155">Control seed ({ctrl_seed})</text>
</svg>
"""
    out_path.write_text(svg, encoding="utf-8")
    return out_path


def extract_pdf_vector_bundles(pdf_path: Path, page_num: int | None = None, min_points: int = 20) -> list[dict]:
    """Extract equal-length vector curve bundles from one or all PDF pages."""
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ValueError("PDF vector extraction requires pypdf (pip install pypdf)") from None

    reader = PdfReader(str(pdf_path))
    if page_num is not None:
        if page_num < 1 or page_num > len(reader.pages):
            raise ValueError(f"page {page_num} out of range (1..{len(reader.pages)})")
        page_indices = [page_num - 1]
    else:
        page_indices = list(range(len(reader.pages)))

    coord_re = re.compile(rb"([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)\s+([ml])\b")
    bundles: list[dict] = []
    for pidx in page_indices:
        page = reader.pages[pidx]
        fig_labels = extract_page_figure_labels(page)
        streams: list[tuple[str, bytes]] = []
        contents = page.get_contents()
        if contents is not None:
            try:
                streams.append(("page", contents.get_data()))
            except Exception:
                pass
        resources = page.get("/Resources") or {}
        xobjs = resources.get("/XObject") or {}
        for name, ref in xobjs.items():
            try:
                obj = ref.get_object()
                if obj.get("/Subtype") == "/Form":
                    streams.append((str(name), obj.get_data()))
            except Exception:
                continue

        for stream_name, data in streams:
            raw_paths: list[list[float]] = []
            current: list[float] = []
            for line in data.splitlines():
                m = coord_re.search(line)
                if not m:
                    continue
                y_val = float(m.group(2))
                op = m.group(3)
                if op == b"m":
                    if len(current) >= min_points:
                        raw_paths.append(current)
                    current = [y_val]
                else:
                    current.append(y_val)
            if len(current) >= min_points:
                raw_paths.append(current)

            by_len: dict[int, list[list[float]]] = {}
            for p in raw_paths:
                if max(p) - min(p) <= 1e-6:
                    continue
                by_len.setdefault(len(p), []).append(p)
            for length, paths in sorted(by_len.items()):
                bundles.append({
                    "page": pidx + 1,
                    "stream": stream_name,
                    "figure_context": fig_labels,
                    "length": length,
                    "curves": paths,
                })
    return bundles


def cmd_prng_pdf(args) -> dict:
    """Two-stage generic PDF vector-plot PRNG detector:
    Stage 1: Multi-PRNG broad screening over curve offsets and 2nd differences.
    Stage 2: Out-of-sample 2-parameter linear envelope reconstruction, control-seed
             comparison, reference-vs-member min/max bound check, and optional SVG plot.
    """
    if np is None:
        raise ValueError("prng-pdf requires numpy (pip install numpy)")
    bundles = extract_pdf_vector_bundles(args.file, page_num=args.page, min_points=args.min_points)
    seeds = parse_seed_spec(args.seeds) if args.seeds else list(range(0, 51)) + [123, 1234, 2024, 2025, 2026, 2027]
    families = ["np_default_rng_normal", "np_random_state_normal", "python_random_gauss"]

    def make_stream(family: str, seed: int, n_chunks: int, length: int) -> np.ndarray:
        if family == "np_default_rng_normal":
            return np.random.default_rng(seed).standard_normal((n_chunks, length))
        if family == "np_random_state_normal":
            return np.random.RandomState(seed).randn(n_chunks, length)
        prng = random.Random(seed)
        return np.array([prng.gauss(0.0, 1.0) for _ in range(n_chunks * length)], dtype=float).reshape(n_chunks, length)

    def norm_rows(mat: np.ndarray) -> np.ndarray:
        mu = mat.mean(axis=1, keepdims=True)
        sd = mat.std(axis=1, keepdims=True)
        sd = np.where(sd < 1e-12, 1.0, sd)
        return (mat - mu) / sd

    findings = []
    bundles_checked = 0

    for bundle in bundles:
        curves = np.asarray(bundle["curves"], dtype=float)
        n_curves, length = curves.shape
        if n_curves < 1 or length < args.min_points:
            continue
        bundles_checked += 1
        y_span = float(curves.max() - curves.min())
        if y_span <= 1e-9:
            continue

        diff2 = np.diff(curves, n=2, axis=1)
        offset_rows = []
        offset_pairs = []
        if 2 <= n_curves <= 40:
            ref_indices = list(range(max(0, n_curves - 8), n_curves)) + list(range(min(6, n_curves)))
            seen_refs = []
            for ri in ref_indices:
                if ri not in seen_refs:
                    seen_refs.append(ri)
            for ci in range(n_curves):
                for ri in seen_refs:
                    if ci == ri:
                        continue
                    d = curves[ci, 1:] - curves[ri, 1:]
                    if np.std(d) > 1e-6:
                        offset_rows.append(d)
                        offset_pairs.append((ci, ri))
                    if len(offset_rows) >= 500:
                        break
                if len(offset_rows) >= 500:
                    break

        diff2_norm = norm_rows(diff2)
        off_mat = np.asarray(offset_rows, dtype=float) if offset_rows else None
        off_norm = norm_rows(off_mat) if off_mat is not None else None

        n_chunks = max(n_curves, 8)
        best_stage1 = None
        corr_thresh = args.threshold if length >= 30 else max(args.threshold, 0.95)

        # --- Stage 1: Broad screening ---
        for family in families:
            for seed in seeds:
                stream = make_stream(family, seed, n_chunks, length)
                if off_norm is not None:
                    s_off = stream[:, 1:]
                    s_off_norm = norm_rows(s_off)
                    corr_mat = np.abs((off_norm @ s_off_norm.T) / s_off.shape[1])
                    max_idx = np.unravel_index(int(np.argmax(corr_mat)), corr_mat.shape)
                    max_r = float(corr_mat[max_idx])
                    if max_r >= corr_thresh and (best_stage1 is None or max_r > best_stage1["max_abs_r"]):
                        best_stage1 = {
                            "signal": "curve_offset",
                            "family": family,
                            "seed": seed,
                            "max_abs_r": max_r,
                            "best_row": int(max_idx[0]),
                            "best_chunk": int(max_idx[1]),
                            "corr_mat": corr_mat,
                            "stream": stream,
                        }
                s_d2 = np.diff(stream, n=2, axis=1)
                d2_corr = np.abs((diff2_norm @ norm_rows(s_d2).T) / s_d2.shape[1])
                d2_idx = np.unravel_index(int(np.argmax(d2_corr)), d2_corr.shape)
                d2_max_r = float(d2_corr[d2_idx])
                if d2_max_r >= corr_thresh and (best_stage1 is None or d2_max_r > best_stage1["max_abs_r"]):
                    best_stage1 = {
                        "signal": "second_diff",
                        "family": family,
                        "seed": seed,
                        "max_abs_r": d2_max_r,
                        "best_row": int(d2_idx[0]),
                        "best_chunk": int(d2_idx[1]),
                        "corr_mat": d2_corr,
                        "stream": stream,
                    }

        if best_stage1 is None:
            continue

        # --- Stage 2: Deep verification & out-of-sample reconstruction ---
        family = best_stage1["family"]
        seed = best_stage1["seed"]
        ctrl_seed = seed + 1
        stream = best_stage1["stream"]
        ctrl_stream = make_stream(family, ctrl_seed, n_chunks, length)

        if best_stage1["signal"] == "curve_offset":
            s_off = stream[:, 1:]
            c_off = ctrl_stream[:, 1:]
            t_vec = np.arange(1, length, dtype=float)
            row0 = best_stage1["best_row"]
            chunk0 = best_stage1["best_chunk"]
            obs0 = off_mat[row0]
            z0 = s_off[chunk0]

            # Fit generic 2-parameter linear envelope (a + b*t)*z on JUST ONE curve
            X0 = np.column_stack([z0, t_vec * z0])
            a_fit, b_fit = np.linalg.lstsq(X0, obs0, rcond=None)[0]
            env = a_fit + b_fit * t_vec
            sign_agree = float(np.mean(np.sign(obs0) == np.sign(z0 * env)))

            # Map every curve to its best (ref_curve, chunk) pair under the SAME fitted envelope (out-of-sample!)
            tol = y_span * 1e-6
            # Group best matches per unique curve index ci (excluding self-reference)
            best_per_curve: dict[int, tuple[float, int, int, int, float]] = {}
            for pair_idx, (ci, ri) in enumerate(offset_pairs):
                obs_vec = off_mat[pair_idx]
                preds = s_off * env[None, :]
                maes = np.mean(np.abs(preds - obs_vec[None, :]), axis=1)
                best_k = int(np.argmin(maes))
                best_mae = float(maes[best_k])
                exact_cnt = int(np.sum(np.abs(preds[best_k] - obs_vec) < tol))
                if ci not in best_per_curve or best_mae < best_per_curve[ci][0]:
                    best_per_curve[ci] = (best_mae, ri, best_k, exact_cnt, float(np.max(np.abs(preds[best_k] - obs_vec))))

            # Keep curves that genuinely match the PRNG stream (normalized MAE < 1e-3 or >= 50% exact points)
            verified_members = [
                (ci, ri, k, exact_cnt, mae, max_err)
                for ci, (mae, ri, k, exact_cnt, max_err) in sorted(best_per_curve.items())
                if (mae / y_span < 1e-3) or (exact_cnt >= 0.5 * (length - 1))
            ]
            # Control seed evaluation using the exact same envelope on the same curves
            ctrl_exact_total = 0
            ctrl_maes = []
            for ci, ri, k, _, _, _ in verified_members:
                obs_vec = curves[ci, 1:] - curves[ri, 1:]
                c_pred = c_off[k] * env
                ctrl_exact_total += int(np.sum(np.abs(c_pred - obs_vec) < tol))
                ctrl_maes.append(float(np.mean(np.abs(c_pred - obs_vec))))

            exact_total = sum(m[3] for m in verified_members)
            pts_total = len(verified_members) * (length - 1)
            norm_mae = (sum(m[4] for m in verified_members) / len(verified_members) / y_span) if verified_members else float("inf")
            ctrl_norm_mae = (sum(ctrl_maes) / len(ctrl_maes) / y_span) if ctrl_maes else 0.0
            c_corr_max = float(np.max(np.abs((off_norm[row0 : row0 + 1] @ norm_rows(c_off).T) / s_off.shape[1])))

            # Reference-vs-member [min, max] bound check across grouped curves
            by_ref: dict[int, list[int]] = {}
            for ci, ri, _, _, _, _ in verified_members:
                by_ref.setdefault(ri, []).append(ci)
            bound_violations = []
            for ri, members in sorted(by_ref.items()):
                if len(members) < 2:
                    continue
                mem_arr = curves[members, :]
                ref_arr = curves[ri, :]
                mins = mem_arr.min(axis=0)
                maxs = mem_arr.max(axis=0)
                outside_steps = [int(s) for s in range(length) if ref_arr[s] < mins[s] - tol or ref_arr[s] > maxs[s] + tol]
                if outside_steps:
                    bound_violations.append({
                        "ref_curve_index": ri,
                        "member_count": len(members),
                        "outside_step_count": len(outside_steps),
                        "sample_steps": outside_steps[:8],
                    })

            strong = pts_total > 0 and (exact_total / pts_total >= 0.90) and (norm_mae < 1e-5)
            grade = "Strong Reproducible Match (Stage 2 Verified)" if strong else "Preliminary Flag (Needs Manual Check)"

            plot_path_str = None
            if getattr(args, "evidence_dir", None) is not None and verified_members:
                # Pick an out-of-sample curve if available (different from row0's curve)
                plot_m = verified_members[-1]
                obs_plot = curves[plot_m[0], 1:] - curves[plot_m[1], 1:]
                pred_plot = s_off[plot_m[2]] * env
                ctrl_plot = c_off[plot_m[2]] * env
                svg_file = Path(args.evidence_dir) / f"page{bundle['page']}_seed{seed}_vs_control.svg"
                fig_hint = bundle["figure_context"][0][:60] if bundle["figure_context"] else bundle["stream"]
                write_offset_comparison_svg(
                    svg_file,
                    title=f"{args.file.name} · Page {bundle['page']} ({fig_hint})",
                    obs=obs_plot,
                    pred_match=pred_plot,
                    pred_ctrl=ctrl_plot,
                    seed=seed,
                    ctrl_seed=ctrl_seed,
                    family=family,
                    exact_ratio=f"{exact_total}/{pts_total} ({100.0*exact_total/pts_total:.1f}%)",
                    mae_norm=norm_mae,
                    ctrl_mae_norm=ctrl_norm_mae,
                )
                plot_path_str = str(svg_file)

            findings.append({
                "evidence_grade": grade,
                "page": bundle["page"],
                "stream": bundle["stream"],
                "figure_context": bundle["figure_context"],
                "signal": "curve_offset",
                "curves_in_bundle": n_curves,
                "points_per_curve": length,
                "family": family,
                "seed": seed,
                "stage1_max_abs_r": round(best_stage1["max_abs_r"], 6),
                "sign_agreement": round(sign_agree, 4),
                "envelope_linear_decay_ratio": round(-a_fit / b_fit, 4) if abs(b_fit) > 1e-9 else None,
                "verified_curves": len(verified_members),
                "exact_point_matches": exact_total,
                "total_points_evaluated": pts_total,
                "out_of_sample_norm_mae": float(f"{norm_mae:.3e}") if math.isfinite(norm_mae) else None,
                "control_seed": ctrl_seed,
                "control_max_abs_r": round(c_corr_max, 6),
                "control_exact_point_matches": ctrl_exact_total,
                "control_norm_mae": float(f"{ctrl_norm_mae:.3e}"),
                "ref_bound_violations": bound_violations,
                "evidence_plot": plot_path_str,
            })
        else:
            c_d2 = np.diff(ctrl_stream, n=2, axis=1)
            c_d2_r = float(np.max(np.abs((diff2_norm[best_stage1["best_row"] : best_stage1["best_row"] + 1] @ norm_rows(c_d2).T) / c_d2.shape[1])))
            matched_cnt = int(np.sum(np.max(best_stage1["corr_mat"], axis=1) >= corr_thresh))
            findings.append({
                "evidence_grade": "Strong Reproducible Match (Stage 2 Verified)" if best_stage1["max_abs_r"] >= 0.99 else "Preliminary Flag (Needs Manual Check)",
                "page": bundle["page"],
                "stream": bundle["stream"],
                "figure_context": bundle["figure_context"],
                "signal": "second_diff",
                "curves_in_bundle": n_curves,
                "points_per_curve": length,
                "family": family,
                "seed": seed,
                "stage1_max_abs_r": round(best_stage1["max_abs_r"], 6),
                "verified_curves": matched_cnt,
                "control_seed": ctrl_seed,
                "control_max_abs_r": round(c_d2_r, 6),
            })

    return {
        "institution": "ETH Zurich SRI Lab",
        "check": "prng-pdf",
        "file": args.file.name,
        "bundles_checked": bundles_checked,
        "families_tested": families,
        "seeds_tested": len(seeds),
        "flagged": len(findings),
        "findings": findings,
        "benign_explanations": [
            "Conceptual illustrations, synthetic simulations, or scatter jitter legitimately use PRNGs.",
            "Confirm whether the figure caption describes empirical experimental runs and inspect raw logs and plotting scripts.",
        ],
        "next_step": "Trace the flagged figure's curves back to raw training logs and plotting scripts; regenerate the figure from logs if placeholder curves were used.",
    }


def extract_pdf_vector_series(pdf_path: Path, page_num: int, min_points: int = 15) -> list[tuple[str, list[float]]]:
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ValueError("PDF vector extraction requires pypdf (pip install pypdf)") from None

    reader = PdfReader(str(pdf_path))
    if page_num < 1 or page_num > len(reader.pages):
        raise ValueError(f"page {page_num} out of range (1..{len(reader.pages)})")
    page = reader.pages[page_num - 1]
    streams: list[tuple[str, bytes]] = []
    contents = page.get_contents()
    if contents is not None:
        streams.append(("page", contents.get_data()))
    resources = page.get("/Resources") or {}
    xobjs = resources.get("/XObject") or {}
    for name, ref in xobjs.items():
        obj = ref.get_object()
        if obj.get("/Subtype") == "/Form":
            streams.append((str(name), obj.get_data()))

    series: list[tuple[str, list[float]]] = []
    coord_re = re.compile(rb"([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)\s+([ml])\b")
    for stream_name, data in streams:
        current: list[float] = []
        idx = 0
        for line in data.splitlines():
            m = coord_re.search(line)
            if not m:
                continue
            y_val = float(m.group(2))
            op = m.group(3)
            if op == b"m":
                if len(current) >= min_points:
                    idx += 1
                    series.append((f"p{page_num}:{stream_name}:path{idx}", current))
                current = [y_val]
            else:
                current.append(y_val)
        if len(current) >= min_points:
            idx += 1
            series.append((f"p{page_num}:{stream_name}:path{idx}", current))
    return series


def parse_seed_spec(spec: str) -> list[int]:
    if not spec:
        return list(DEFAULT_SEEDS)
    seeds: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part and not part.startswith("-"):
            a, b = part.split("-", 1)
            seeds.extend(range(int(a), int(b) + 1))
        else:
            seeds.append(int(part))
    return sorted(set(seeds))


def cmd_prng_scan(args) -> dict:
    families = ["python_random_gauss", "python_random_uniform"]
    if np is not None:
        families = [
            "np_default_rng_normal",
            "np_default_rng_uniform",
            "np_random_state_normal",
            "np_random_state_uniform",
            *families,
        ]
    seeds = parse_seed_spec(args.seeds)
    targets: list[tuple[str, list[float]]] = []

    if args.pdf:
        if args.page is None:
            raise ValueError("--page is required when using --pdf")
        targets = extract_pdf_vector_series(args.file, args.page, min_points=args.min_points)
    else:
        cols = read_all_numeric_columns(args.file)
        if args.col:
            if args.col not in cols:
                raise ValueError(f"{args.file.name}: numeric column {args.col!r} not found")
            col_names = [args.col]
        else:
            col_names = [c for c in cols if c != args.ref_col]
        ref_vals = None
        if args.mode == "offset":
            if not args.ref_col or args.ref_col not in cols:
                raise ValueError("--mode offset requires a valid --ref-col")
            ref_vals = cols[args.ref_col]
        for c in col_names:
            vals = cols[c]
            if ref_vals is not None:
                if len(vals) != len(ref_vals):
                    continue
                vals = [a - b for a, b in zip(vals, ref_vals)]
            if args.skip_first > 0:
                vals = vals[args.skip_first :]
            if len(vals) >= args.min_points:
                targets.append((c, vals))

    findings = []
    for label, raw_vals in targets:
        obs = second_diff(raw_vals) if args.mode == "diff2" else raw_vals
        n = len(obs)
        if n < 5:
            continue
        best = None
        for family in families:
            for seed in seeds:
                cand_raw = generate_prng_series(family, seed, n + (2 if args.mode == "diff2" else 0))
                cand = second_diff(cand_raw) if args.mode == "diff2" else cand_raw
                r, slope, intercept, mae = pearson_and_affine(cand, obs)
                score = abs(r)
                if score >= args.threshold:
                    if best is None or score > best["abs_r"]:
                        ctrl_seed = seed + 1 if seed != 99991 else 1
                        ctrl_raw = generate_prng_series(family, ctrl_seed, len(cand_raw))
                        ctrl = second_diff(ctrl_raw) if args.mode == "diff2" else ctrl_raw
                        ctrl_r, _, _, ctrl_mae = pearson_and_affine(ctrl, obs)
                        best = {
                            "series": label,
                            "mode": args.mode,
                            "points": n,
                            "family": family,
                            "seed": seed,
                            "abs_r": round(score, 8),
                            "r": round(r, 8),
                            "affine_slope": round(slope, 6),
                            "affine_intercept": round(intercept, 6),
                            "mae": round(mae, 8),
                            "control_seed": ctrl_seed,
                            "control_abs_r": round(abs(ctrl_r), 6),
                            "control_mae": round(ctrl_mae, 6),
                        }
        if best is not None:
            findings.append(best)

    return {
        "institution": "ETH Zurich SRI Lab",
        "check": "prng-scan",
        "file": args.file.name,
        "mode": args.mode,
        "families_tested": families,
        "seeds_tested": len(seeds),
        "series_checked": len(targets),
        "flagged": len(findings),
        "findings": findings,
        "benign_explanations": [
            "Illustrative diagrams, synthetic simulations, and scatter-plot jitter legitimately use PRNGs.",
            "Short series (< 15 points) can produce chance correlations across large seed banks.",
        ],
        "next_step": "Verify whether the figure caption describes empirical runs, and trace the plotted values back to raw training logs and plotting scripts.",
    }


def cmd_table_mean(args) -> dict:
    tolerance = parse_decimal(args.tolerance)
    if tolerance < 0:
        raise ValueError("tolerance must be non-negative")
    n = len(args.runs)
    checked = missing = 0
    findings = []
    for row_num, cells in read_csv_columns(args.file, [args.reported, *args.runs]):
        vals = []
        for col_name, cell in zip([args.reported, *args.runs], cells):
            if not cell:
                vals.append(None)
            else:
                try:
                    vals.append(parse_decimal(cell))
                except ValueError as exc:
                    raise ValueError(f"{args.file.name} row {row_num} column {col_name}: {exc}") from None
        if any(v is None for v in vals):
            missing += 1
            continue
        reported, *runs = vals
        total = sum(runs)
        checked += 1
        mean_diff = abs(total - n * reported)
        outside_range = reported < min(runs) or reported > max(runs)
        if mean_diff > tolerance * n or outside_range:
            findings.append({
                "row": row_num,
                "reported": str(reported),
                "recomputed_mean": f"{total / n:.12g}",
                "run_min": str(min(runs)),
                "run_max": str(max(runs)),
                "outside_run_range": outside_range,
            })
    if checked == 0:
        raise ValueError("no complete numeric rows found to recompute")
    return {
        "institution": "ETH Zurich SRI Lab",
        "check": "table-mean",
        "file": args.file.name,
        "reported_col": args.reported,
        "run_cols": args.runs,
        "tolerance": str(tolerance),
        "rows_checked": checked,
        "rows_missing": missing,
        "flagged": len(findings),
        "findings": findings,
        "benign_explanations": [
            "Weighted averages, macro vs. micro averaging, EWMA smoothing order, or reporting best-of-N instead of mean.",
        ],
        "next_step": "Check table/figure caption definitions, smoothing formulas, and unrounded run logs.",
    }


def cmd_curve_scale(args) -> dict:
    cols = read_all_numeric_columns(args.file)
    names = sorted(cols.keys())
    checked_pairs = 0
    findings = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = cols[names[i]], cols[names[j]]
            if len(a) != len(b) or len(a) < args.min_points:
                continue
            checked_pairs += 1
            r, slope, intercept, mae = pearson_and_affine(a, b)
            if abs(r) >= args.threshold:
                findings.append({
                    "col_a": names[i],
                    "col_b": names[j],
                    "points": len(a),
                    "r": round(r, 8),
                    "affine_slope": round(slope, 6),
                    "affine_intercept": round(intercept, 6),
                    "mae": round(mae, 8),
                })
    return {
        "institution": "ETH Zurich SRI Lab",
        "check": "curve-scale",
        "file": args.file.name,
        "pairs_checked": checked_pairs,
        "flagged": len(findings),
        "findings": findings,
        "benign_explanations": [
            "Unit conversions, normalized/derived metrics, monotonic step indices, or deterministic schedules.",
        ],
        "next_step": "Confirm whether the two columns represent independent runs or deterministic transformations of the same series.",
    }


def cmd_baseline_diff(args) -> dict:
    def load_indexed(path: Path):
        data = {}
        for row_num, (key, val) in read_csv_columns(path, [args.key, args.value]):
            if not key or key in data:
                raise ValueError(f"{path.name}: row {row_num} has empty or duplicate key in column {args.key!r}")
            try:
                num = parse_decimal(val) if val else None
            except ValueError as exc:
                raise ValueError(f"{path.name} row {row_num} column {args.value}: {exc}") from None
            data[key] = (row_num, num)
        if not data:
            raise ValueError(f"{path.name}: no data rows found")
        return data

    before = load_indexed(args.before)
    after = load_indexed(args.after)
    checked = changed = missing = 0
    findings = []
    for key in sorted(before.keys() | after.keys()):
        if key not in before:
            findings.append({"status": "only_in_reported", "reported_row": after[key][0]})
        elif key not in after:
            findings.append({"status": "only_in_original", "original_row": before[key][0]})
        else:
            r1, v1 = before[key]
            r2, v2 = after[key]
            if v1 is None or v2 is None:
                missing += 1
                findings.append({"status": "missing_value", "original_row": r1, "reported_row": r2})
            else:
                checked += 1
                if v1 != v2:
                    changed += 1
                    findings.append({
                        "status": "changed",
                        "original_row": r1,
                        "reported_row": r2,
                        "original": str(v1),
                        "reported": str(v2),
                        "delta": str(v2 - v1),
                    })
    return {
        "institution": "ETH Zurich SRI Lab",
        "check": "baseline-diff",
        "original_file": args.before.name,
        "reported_file": args.after.name,
        "key_col": args.key,
        "value_col": args.value,
        "comparable": checked,
        "changed": changed,
        "missing": missing,
        "unmatched": len(before.keys() ^ after.keys()),
        "flagged": len(findings),
        "findings": findings,
        "benign_explanations": [
            "Re-running baselines under unified compute budgets, dataset splits, or metric definitions.",
        ],
        "next_step": "Verify whether the paper states baseline scores were copied from original papers or re-run under new settings.",
    }


def format_text(res: dict) -> str:
    lines = [f"[{res['institution']} / {res['check']}] file={res.get('file', res.get('reported_file', ''))} flagged={res['flagged']}"]
    for f in res["findings"]:
        if res["check"] == "prng-scan":
            lines.append(
                f"  - series={f['series']} ({f['mode']}, n={f['points']}): matched {f['family']}(seed={f['seed']}) "
                f"|r|={f['abs_r']}, mae={f['mae']} (control seed={f['control_seed']}: |r|={f['control_abs_r']})"
            )
        elif res["check"] == "prng-pdf":
            if "exact_point_matches" in f:
                lines.append(
                    f"  - [{f['evidence_grade']}] page {f['page']} {f['stream']} ({f['curves_in_bundle']} curves x {f['points_per_curve']} pts): "
                    f"{f['family']}(seed={f['seed']}) matched {f['exact_point_matches']}/{f['total_points_evaluated']} points "
                    f"(norm MAE={f['out_of_sample_norm_mae']}, sign={f['sign_agreement']}) vs control seed={f['control_seed']} "
                    f"({f['control_exact_point_matches']}/{f['total_points_evaluated']}, norm MAE={f['control_norm_mae']})"
                )
                if f.get("ref_bound_violations"):
                    lines.append(f"    ref-vs-member [min, max] bound violations: {len(f['ref_bound_violations'])} group(s)")
                if f.get("evidence_plot"):
                    lines.append(f"    evidence plot: {f['evidence_plot']}")
            else:
                lines.append(
                    f"  - [{f['evidence_grade']}] page {f['page']} {f['stream']} ({f['signal']}): "
                    f"{f['verified_curves']} curve(s) matched {f['family']}(seed={f['seed']}) "
                    f"max|r|={f['stage1_max_abs_r']} (control seed={f['control_seed']}: max|r|={f['control_max_abs_r']})"
                )
        elif res["check"] == "table-mean":
            note = " [OUTSIDE MIN-MAX]" if f["outside_run_range"] else ""
            lines.append(
                f"  - row {f['row']}: reported={f['reported']}, recomputed={f['recomputed_mean']} "
                f"(range [{f['run_min']}, {f['run_max']}]){note}"
            )
        elif res["check"] == "curve-scale":
            lines.append(
                f"  - {f['col_a']} vs {f['col_b']} (n={f['points']}): r={f['r']}, "
                f"y ≈ {f['affine_slope']}*x + {f['affine_intercept']} (mae={f['mae']})"
            )
        elif res["check"] == "baseline-diff":
            if f["status"] == "changed":
                lines.append(
                    f"  - orig row {f['original_row']} -> reported row {f['reported_row']}: "
                    f"{f['original']} -> {f['reported']} (delta {f['delta']})"
                )
            elif f["status"] == "only_in_original":
                lines.append(f"  - only in original row {f['original_row']}")
            elif f["status"] == "only_in_reported":
                lines.append(f"  - only in reported row {f['reported_row']}")
            else:
                lines.append(f"  - orig row {f['original_row']} -> reported row {f['reported_row']}: missing value")
    lines.append(f"  Next step: {res['next_step']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ETH Zurich SRI Lab numerical irregularity checks (offline, read-only).")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON output")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("prng-scan", help="Scan curves/offsets/2nd-diffs against common PRNG families and seeds")
    p.add_argument("file", type=Path)
    p.add_argument("--pdf", action="store_true", help="Extract vector curve paths from a PDF page instead of reading CSV")
    p.add_argument("--page", type=int, help="1-based PDF page number (with --pdf)")
    p.add_argument("--col", help="Target CSV column (default: all numeric columns)")
    p.add_argument("--ref-col", help="Reference CSV column for --mode offset")
    p.add_argument("--mode", choices=("raw", "offset", "diff2"), default="raw")
    p.add_argument("--skip-first", type=int, default=0, help="Skip initial N points (e.g. shared origin step 0)")
    p.add_argument("--seeds", default="", help="Comma-separated seeds or ranges, e.g. 0-100,2026")
    p.add_argument("--threshold", type=float, default=0.999, help="Minimum |r| to flag (default 0.999)")
    p.add_argument("--min-points", type=int, default=15, help="Minimum series length (default 15)")
    p.set_defaults(func=cmd_prng_scan)

    p = sub.add_parser("prng-pdf", help="Scan all (or one) PDF pages for PRNG-generated vector curve bundles")
    p.add_argument("file", type=Path)
    p.add_argument("--page", type=int, default=None, help="Optional 1-based page number (default: scan all pages)")
    p.add_argument("--seeds", default="", help="Comma-separated seeds or ranges (default 0-50,123,1234,2024-2027)")
    p.add_argument("--threshold", type=float, default=0.85, help="Minimum |r| for n>=30 (default 0.85)")
    p.add_argument("--min-points", type=int, default=20, help="Minimum points per vector curve (default 20)")
    p.add_argument("--evidence-dir", type=Path, default=None, help="Optional directory to save side-by-side SVG verification plots")
    p.set_defaults(func=cmd_prng_pdf)

    p = sub.add_parser("table-mean", help="Recompute equal-weight averages and check min-max bounds")
    p.add_argument("file", type=Path)
    p.add_argument("reported")
    p.add_argument("runs", nargs="+")
    p.add_argument("--tolerance", default="0", help="Absolute rounding tolerance")
    p.set_defaults(func=cmd_table_mean)

    p = sub.add_parser("curve-scale", help="Detect near-exact linear/affine rescaling between CSV columns")
    p.add_argument("file", type=Path)
    p.add_argument("--threshold", type=float, default=0.9999)
    p.add_argument("--min-points", type=int, default=10)
    p.set_defaults(func=cmd_curve_scale)

    p = sub.add_parser("baseline-diff", help="Keyed comparison between original and reported baseline CSVs")
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    p.add_argument("key")
    p.add_argument("value")
    p.set_defaults(func=cmd_baseline_diff)

    args = parser.parse_args(argv)
    try:
        with localcontext() as ctx:
            ctx.prec = 240
            res = args.func(args)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(format_text(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
