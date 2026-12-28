#!/usr/bin/env python3
"""Render a cinema-grade 1920x1080 H.264 MP4 from the transient OpenFOAM 14 case.

Layout (dark aerospace theme, 16:9 HD):
  - Top-Left  : YZ cross-section at x = 2.80 m — normalized vorticity omega_x / velocity
                showing alternating Karman vortices peeling off the round rocket tank
  - Top-Right : XZ side profile at y = 0.00 m — pressure coefficient Cp surging below
                and turbulent separated wake above the full 6 m rocket body
  - Bottom-Left  : Live oscillating crosswind drag Fz(t) and lateral shedding force Fy(t)
  - Bottom-Right : Live oscillating pitching moment My(t) + telemetry readout

Saves:
  - paraview_transient_vortex/rocket_vortex_shedding_hd.mp4
  - paraview_transient_vortex/vortex_shedding_hero_frame.png
"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path
from typing import List, Tuple

import imageio.v2 as imageio
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Polygon
import numpy as np
from scipy.interpolate import griddata

ROOT = Path(r"C:\Users\susha\OneDrive\Desktop\rocket_cfd_study")
CASE = ROOT / "paraview_transient_vortex"
OUT_MP4 = CASE / "rocket_vortex_shedding_hd.mp4"
OUT_HERO = CASE / "vortex_shedding_hero_frame.png"

sys.path.insert(0, str(ROOT))
from generate_rocket_stl import build_rocket_profile

BG = "#0b1220"
PANEL = "#111b2e"
GRID_C = "#23324d"
TEXT = "#e2e8f0"
MUTED = "#94a3b8"
CYAN = "#38bdf8"
CORAL = "#fb7185"
AMBER = "#fbbf24"
U_INF = 20.0
NUM_RE = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


def rocket_poly_xz() -> np.ndarray:
    prof = build_rocket_profile()
    return np.vstack([
        np.column_stack([prof[:, 0], prof[:, 1]]),
        np.column_stack([prof[::-1, 0], -prof[::-1, 1]]),
    ])


def mask_rocket_xz(gx: np.ndarray, gz: np.ndarray) -> np.ndarray:
    prof = build_rocket_profile()
    r = np.interp(gx, prof[:, 0], prof[:, 1], left=-1.0, right=-1.0)
    return (gx >= 0.0) & (gx <= 6.0) & (np.abs(gz) <= r + 0.01)


def parse_forces(path: Path) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    ts, fy, fz, my = [], [], [], []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        nums = [float(x) for x in NUM_RE.findall(s)]
        if len(nums) >= 13:
            ts.append(nums[0])
            fy.append(nums[2] + nums[5])
            fz.append(nums[3] + nums[6])
            my.append(nums[8] + nums[11])
    return np.asarray(ts), np.asarray(fy), np.asarray(fz), np.asarray(my)


def list_slice_times(slices_root: Path) -> List[Tuple[float, Path]]:
    items = []
    for d in slices_root.iterdir():
        if d.is_dir():
            try:
                t = float(d.name)
            except ValueError:
                continue
            if t > 0.0 and (d / "xSlice.xy").exists() and (d / "ySlice.xy").exists():
                items.append((t, d))
    items.sort(key=lambda x: x[0])
    return items


def load_xy_grid_xslice(path: Path, gy, gz, GY, GZ):
    """xSlice at x = 2.80 m: columns (x, y, z, p, Ux, Uy, Uz). Returns speed & vorticity."""
    arr = np.loadtxt(path, comments="#")
    pts = np.column_stack([arr[:, 1], arr[:, 2]])
    uy = griddata(pts, arr[:, 5], (GY, GZ), method="linear")
    uz = griddata(pts, arr[:, 6], (GY, GZ), method="linear")
    mask = (GY * GY + GZ * GZ) <= (0.505 ** 2)
    uy = np.where(mask, np.nan, uy)
    uz = np.where(mask, np.nan, uz)
    umag = np.hypot(uy, uz) / U_INF
    # Vorticity omega_x = dUz/dy - dUy/dz
    dy = gy[1] - gy[0]
    dz = gz[1] - gz[0]
    duz_dy = np.gradient(np.nan_to_num(uz, nan=0.0), dy, axis=1)
    duy_dz = np.gradient(np.nan_to_num(uy, nan=0.0), dz, axis=0)
    wx = np.where(mask, np.nan, (duz_dy - duy_dz) * 1.0 / U_INF)
    return umag, wx, uy / U_INF, uz / U_INF


def load_xy_grid_yslice(path: Path, gx, gz, GX, GZ):
    """ySlice at y = 0.00 m: columns (x, y, z, p, Ux, Uy, Uz). Returns Cp."""
    arr = np.loadtxt(path, comments="#")
    pts = np.column_stack([arr[:, 0], arr[:, 2]])
    cp = griddata(pts, arr[:, 3] / (0.5 * U_INF * U_INF), (GX, GZ), method="linear")
    ux = griddata(pts, arr[:, 4] / U_INF, (GX, GZ), method="linear")
    uz = griddata(pts, arr[:, 6] / U_INF, (GX, GZ), method="linear")
    mask = mask_rocket_xz(GX, GZ)
    return np.where(mask, np.nan, cp), np.where(mask, np.nan, np.hypot(ux, uz))


def main() -> None:
    slices_root = CASE / "postProcessing" / "slicesAnim"
    force_path = CASE / "postProcessing" / "forcesBody" / "0" / "forces.dat"
    times = list_slice_times(slices_root)
    if not times:
        raise RuntimeError(f"No slice frames found in {slices_root}")
    print(f"Found {len(times)} transient slice frames (t = {times[0][0]:.3f} .. {times[-1][0]:.3f} s)")

    ft, fy, fz, my = parse_forces(force_path)
    print(f"Forces history: {len(ft)} samples | Fy range [{fy.min():.1f}, {fy.max():.1f}] N | Fz range [{fz.min():.1f}, {fz.max():.1f}] N | My range [{my.min():.1f}, {my.max():.1f}] N*m")

    # Pre-build common interpolation grids
    gy = np.linspace(-2.4, 2.4, 150)
    gz_x = np.linspace(-1.4, 9.6, 230)
    GY, GZ_X = np.meshgrid(gy, gz_x)

    gx_y = np.linspace(-1.2, 7.2, 200)
    gz_y = np.linspace(-1.6, 8.8, 200)
    GX_Y, GZ_Y = np.meshgrid(gx_y, gz_y)
    poly_xz = rocket_poly_xz()

    # Pre-compute frame data first for fast rendering
    print("Interpolating OpenFOAM slices...")
    x_frames = []
    y_frames = []
    t_vals = []
    for t, d in times:
        umag_x, wx_x, uy_x, uz_x = load_xy_grid_xslice(d / "xSlice.xy", gy, gz_x, GY, GZ_X)
        cp_y, umag_y = load_xy_grid_yslice(d / "ySlice.xy", gx_y, gz_y, GX_Y, GZ_Y)
        x_frames.append((umag_x, wx_x, uy_x, uz_x))
        y_frames.append((cp_y, umag_y))
        t_vals.append(t)

    # Create figure at exact 1920x1080 (16x9 inches * 120 dpi)
    dpi = 120
    fig = plt.figure(figsize=(16, 9), dpi=dpi, facecolor=BG)
    gs = fig.add_gridspec(2, 2, height_ratios=[1.55, 0.85], width_ratios=[1.0, 1.15],
                          left=0.055, right=0.96, top=0.845, bottom=0.075, wspace=0.20, hspace=0.30)

    ax_x = fig.add_subplot(gs[0, 0], facecolor=PANEL)
    ax_y = fig.add_subplot(gs[0, 1], facecolor=PANEL)
    ax_f = fig.add_subplot(gs[1, 0], facecolor=PANEL)
    ax_m = fig.add_subplot(gs[1, 1], facecolor=PANEL)

    for ax in (ax_x, ax_y, ax_f, ax_m):
        for sp in ax.spines.values():
            sp.set_color("#334155")
            sp.set_linewidth(1.0)
        ax.tick_params(colors=TEXT, labelsize=8.8)

    # Static titles & labels
    title_text = fig.text(0.055, 0.948,
                          "OpenFOAM 14 Transient 3-D CFD — Crosswind Flow & Wake Around Reusable Rocket",
                          color="#f8fafc", fontsize=15.5, fontweight="bold")
    sub_text = fig.text(0.055, 0.912,
                        "Full 3-D PIMPLE (k-ω SST)  •  U∞ = 20 m/s (+Z)  •  α = 90°  •  ReD = 1.33×10⁶  •  L = 6.0 m, D = 1.0 m  •  100 Real Frames",
                        color=MUTED, fontsize=10.0)
    clock_text = fig.text(0.96, 0.928, "t = 0.00 s", color=AMBER, fontsize=16.5, fontweight="bold", ha="right")

    # Initial plot objects for colorbars
    im_x = ax_x.pcolormesh(GY, GZ_X, np.clip(x_frames[0][0], 0.0, 1.55), shading="auto", cmap="inferno", vmin=0.0, vmax=1.55)
    cb_x = fig.colorbar(im_x, ax=ax_x, pad=0.025, aspect=26)
    cb_x.set_label("|U| / U∞  (cross-section wake)", color=TEXT, fontsize=9)
    cb_x.ax.tick_params(colors=TEXT, labelsize=8)
    ax_x.add_patch(Circle((0, 0), 0.50, facecolor="#1e293b", edgecolor="#f8fafc", lw=1.4, zorder=6))
    ax_x.set_title("Cross-Section Through Tank (x = 2.80 m): Velocity & Vorticity", color=TEXT, fontsize=10.8, fontweight="bold", pad=8)
    ax_x.set_xlabel("Side coordinate y (m)", color=TEXT, fontsize=9.5)
    ax_x.set_ylabel("Downstream flow z (m)", color=TEXT, fontsize=9.5)
    ax_x.set_aspect("equal")
    ax_x.set_xlim(-2.4, 2.4)
    ax_x.set_ylim(-1.4, 9.6)

    # Vorticity contour overlay placeholder on xSlice (shows swirling eddies sharply!)
    im_y = ax_y.pcolormesh(GX_Y, GZ_Y, np.clip(y_frames[0][0], -1.5, 1.0), shading="auto", cmap="RdBu_r", vmin=-1.5, vmax=1.0)
    cb_y = fig.colorbar(im_y, ax=ax_y, pad=0.025, aspect=26)
    cb_y.set_label("Pressure coeff. Cp", color=TEXT, fontsize=9)
    cb_y.ax.tick_params(colors=TEXT, labelsize=8)
    ax_y.add_patch(Polygon(poly_xz, closed=True, facecolor="#0f172a", edgecolor="#f8fafc", lw=1.3, zorder=6))
    ax_y.set_title("Rocket Side Profile (y = 0 m): Pressure Surge & Wake", color=TEXT, fontsize=10.8, fontweight="bold", pad=8)
    ax_y.set_xlabel("Rocket axial station x (m, 0 = tail, 6 = nose)", color=TEXT, fontsize=9.5)
    ax_y.set_ylabel("Downstream flow z (m)", color=TEXT, fontsize=9.5)
    ax_y.set_aspect("equal")
    ax_y.set_xlim(-1.2, 7.2)
    ax_y.set_ylim(-1.6, 8.8)

    # Bottom-Left: Live Force History
    t_max = float(t_vals[-1])
    ax_f.grid(color=GRID_C, ls="--", alpha=0.7)
    ax_f.set_xlim(0.0, t_max)
    f_pad = max(80.0, 0.12 * (max(fz.max(), fy.max()) - min(fz.min(), fy.min())))
    ax_f.set_ylim(min(fy.min(), fz.min()) - f_pad, max(fy.max(), fz.max()) + f_pad)
    ax_f.axhline(0, color="#64748b", lw=0.8)
    l_fz, = ax_f.plot([], [], color=CYAN, lw=2.0, label="Crosswind Drag Fz (N)")
    l_fy, = ax_f.plot([], [], color=CORAL, lw=2.0, label="Vortex Side Force Fy (N)")
    dot_fz, = ax_f.plot([], [], "o", color=CYAN, ms=6.5, zorder=5)
    dot_fy, = ax_f.plot([], [], "o", color=CORAL, ms=6.5, zorder=5)
    ax_f.set_title("Live Aerodynamic Forces on Rocket", color=TEXT, fontsize=10.8, fontweight="bold", pad=5)
    ax_f.set_xlabel("Simulation time (s)", color=TEXT, fontsize=9.2)
    ax_f.set_ylabel("Force (N)", color=TEXT, fontsize=9.2)
    leg_f = ax_f.legend(loc="upper right", facecolor="#0f172a", edgecolor="#334155", labelcolor=TEXT, fontsize=8.4)

    # Bottom-Right: Live Pitching Moment History
    ax_m.grid(color=GRID_C, ls="--", alpha=0.7)
    ax_m.set_xlim(0.0, t_max)
    m_pad = max(60.0, 0.15 * (my.max() - my.min() + 1e-6))
    ax_m.set_ylim(my.min() - m_pad, my.max() + m_pad)
    ax_m.axhline(0, color="#64748b", lw=0.8)
    l_my, = ax_m.plot([], [], color=AMBER, lw=2.1, label="Pitching Moment My about CG (N·m)")
    dot_my, = ax_m.plot([], [], "o", color=AMBER, ms=6.5, zorder=5)
    ax_m.set_title("Live Pitching Moment About CG (x = 2.55 m)", color=TEXT, fontsize=10.8, fontweight="bold", pad=5)
    ax_m.set_xlabel("Simulation time (s)", color=TEXT, fontsize=9.2)
    ax_m.set_ylabel("Moment (N·m)", color=TEXT, fontsize=9.2)
    ax_m.legend(loc="lower right", facecolor="#0f172a", edgecolor="#334155", labelcolor=TEXT, fontsize=8.4)
    val_badge = ax_m.text(0.02, 0.90, "", transform=ax_m.transAxes, color="#f8fafc", fontsize=8.7,
                          fontweight="bold", va="top",
                          bbox=dict(boxstyle="round,pad=0.35", fc="#1e293b", ec="#475569"))

    # Render frames into MP4 via imageio-ffmpeg (crop bottom/right cleanly to exact 1920x1072 or pad; macro_block_size=1 avoids resize warning)
    writer = imageio.get_writer(
        str(OUT_MP4), fps=18, codec="libx264", pixelformat="yuv420p", quality=8,
        macro_block_size=1, ffmpeg_params=["-crf", "18"],
    )
    vort_contours = []
    hero_idx = int(len(t_vals) * 0.80)

    print("Encoding HD MP4 frames...")
    for idx, t in enumerate(t_vals):
        umag_x, wx_x, uy_x, uz_x = x_frames[idx]
        cp_y, _ = y_frames[idx]

        # Update top-left velocity + white vorticity swirl contours
        im_x.set_array(np.clip(umag_x, 0.0, 1.55).ravel())
        for coll in vort_contours:
            coll.remove()
        vort_contours.clear()
        cs = ax_x.contour(GY, GZ_X, wx_x, levels=[-0.35, -0.18, 0.18, 0.35],
                          colors=[CYAN, CYAN, CORAL, CORAL], linewidths=0.9, alpha=0.82)
        vort_contours.append(cs)

        # Update top-right pressure contour
        im_y.set_array(np.clip(cp_y, -1.5, 1.0).ravel())

        # Update live charts up to current time t
        msk = ft <= t + 1e-6
        if np.any(msk):
            l_fz.set_data(ft[msk], fz[msk])
            l_fy.set_data(ft[msk], fy[msk])
            l_my.set_data(ft[msk], my[msk])
            dot_fz.set_data([ft[msk][-1]], [fz[msk][-1]])
            dot_fy.set_data([ft[msk][-1]], [fy[msk][-1]])
            dot_my.set_data([ft[msk][-1]], [my[msk][-1]])
            val_badge.set_text(f"Fz = {fz[msk][-1]:+.0f} N  |  Fy = {fy[msk][-1]:+.0f} N  |  My = {my[msk][-1]:+.0f} N·m")

        clock_text.set_text(f"t = {t:.2f} s")

        fig.canvas.draw()
        buf = np.asarray(fig.canvas.buffer_rgba())[:, :, :3].copy()
        writer.append_data(buf)

        if idx == hero_idx:
            fig.savefig(OUT_HERO, dpi=150, facecolor=BG)

        if (idx + 1) % 20 == 0 or idx == len(t_vals) - 1:
            print(f"  Rendered {idx+1}/{len(t_vals)} frames (t = {t:.2f} s)")

    writer.close()
    plt.close(fig)
    print(f"Saved HD MP4: {OUT_MP4} ({OUT_MP4.stat().st_size:,} bytes)")
    print(f"Saved Hero Still: {OUT_HERO}")


if __name__ == "__main__":
    main()
