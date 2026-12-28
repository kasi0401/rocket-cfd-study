#!/usr/bin/env python3
"""Generate publication-quality Plotly interactive HTMLs and Matplotlib PDF/PNG figures.

Produces all 5 manuscript figures plus a unified interactive research dashboard:
  - Figure 1: OpenFOAM surface/symmetry pressure coefficient (Cp) contours
  - Figure 2: OpenFOAM velocity magnitude (|U|/U_inf) contours & streamlines
  - Figure 3: Aerodynamic coefficients (CA, CN, Cm, CD, CL, x_cp/L), mesh study & Re check
  - Figure 4: Landing trajectories (Case A vs Case B, PID vs LQR) + aero force/moment histories
  - Figure 5: Statistical controller comparison (2x2 factorial, wind-speed & uncertainty sweeps)
  - Dashboard: Unified interactive HTML report (`figures/cfd_rocket_dashboard.html`)
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon
import numpy as np
import pandas as pd
from scipy.interpolate import LinearNDInterpolator, griddata
import plotly.graph_objects as go
from plotly.subplots import make_subplots

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SWEEP_RAW = ROOT / "cfd_raw" / "sweep"
FIG_DIR = ROOT / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(ROOT))
from generate_rocket_stl import build_rocket_profile

# Publication styling
PID_COLOR = "#1769aa"       # Steel Blue
LQR_COLOR = "#d1495b"       # Crimson
PID_NO_AERO = "#7fb3d5"     # Light Blue
LQR_NO_AERO = "#ef9a9a"     # Light Red

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["DejaVu Serif", "Times New Roman"],
    "font.size": 10,
    "axes.labelsize": 11,
    "axes.titlesize": 11.5,
    "xtick.labelsize": 9.5,
    "ytick.labelsize": 9.5,
    "legend.fontsize": 9.0,
    "figure.dpi": 200,
    "savefig.dpi": 300,
    "axes.grid": True,
    "grid.linestyle": "--",
    "grid.alpha": 0.4,
    "axes.edgecolor": "#222222",
    "axes.linewidth": 0.9,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def rocket_polygon_xz() -> np.ndarray:
    """Closed 2D (x, z) polygon of rocket outer mold line for masking flow plots."""
    prof = build_rocket_profile()  # (x, r)
    upper = np.column_stack([prof[:, 0], prof[:, 1]])
    lower = np.column_stack([prof[::-1, 0], -prof[::-1, 1]])
    return np.vstack([upper, lower])


def inside_rocket_mask(gx: np.ndarray, gz: np.ndarray) -> np.ndarray:
    prof = build_rocket_profile()
    r_at_x = np.interp(gx, prof[:, 0], prof[:, 1], left=-1.0, right=-1.0)
    return (gx >= 0.0) & (gx <= 6.0) & (np.abs(gz) <= r_at_x + 0.005)


def load_slice_xy(case_name: str, u_inf: float = 20.0) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Load OpenFOAM raw cutPlane ySlice.xy (x, y, z, p, Ux, Uy, Uz)."""
    base = SWEEP_RAW / case_name / "postProcessing" / "cutPlaneSym"
    times = sorted([d for d in base.iterdir() if d.is_dir()], key=lambda d: float(d.name))
    f = times[-1] / "ySlice.xy"
    arr = np.loadtxt(f, comments="#")
    x, z, p, ux, uz = arr[:, 0], arr[:, 2], arr[:, 3], arr[:, 4], arr[:, 6]
    # Note: OpenFOAM incompressible kinematic pressure p = P / rho [m^2/s^2]
    cp = p / (0.5 * u_inf * u_inf)
    umag = np.hypot(ux, uz) / u_inf
    return x, z, cp, ux / u_inf, uz / u_inf


def make_grid(x, z, cp, ux, uz, nx=240, nz=170, xlim=(-2.2, 10.2), zlim=(-3.2, 4.8)):
    gx = np.linspace(xlim[0], xlim[1], nx)
    gz = np.linspace(zlim[0], zlim[1], nz)
    GX, GZ = np.meshgrid(gx, gz)
    pts = np.column_stack([x, z])
    gcp = griddata(pts, cp, (GX, GZ), method="linear")
    gux = griddata(pts, ux, (GX, GZ), method="linear")
    guz = griddata(pts, uz, (GX, GZ), method="linear")
    mask = inside_rocket_mask(GX, GZ)
    gcp = np.where(mask, np.nan, gcp)
    gux = np.where(mask, np.nan, gux)
    guz = np.where(mask, np.nan, guz)
    return gx, gz, GX, GZ, gcp, gux, guz


# ------------------------ FIGURE 1: PRESSURE CONTOURS ------------------------
def make_fig1_pressure() -> go.Figure:
    cases = [("a00_u20", "α = 0° (Pure Tail-First)"),
             ("a06_u20", "α = 6° (Small AoA)"),
             ("a12_u20", "α = 12° (Moderate AoA)"),
             ("a30_u20", "α = 30° (Oblique Descent)"),
             ("a60_u20", "α = 60° (High Crossflow)"),
             ("a90_u20", "α = 90° (Pure Crossflow)")]
    avail = [(c, lbl) for c, lbl in cases if (SWEEP_RAW / c / "postProcessing" / "cutPlaneSym").exists()]
    poly = rocket_polygon_xz()

    # Matplotlib static figure (2x3)
    fig, axes = plt.subplots(2, 3, figsize=(13.5, 6.8), sharex=True, sharey=True)
    axes_flat = axes.ravel()
    cf_last = None
    for idx, (cname, title) in enumerate(avail[:6]):
        ax = axes_flat[idx]
        x, z, cp, ux, uz = load_slice_xy(cname)
        gx, gz, GX, GZ, gcp, _, _ = make_grid(x, z, cp, ux, uz, nx=220, nz=160, xlim=(-2.0, 10.0), zlim=(-3.0, 4.5))
        cf_last = ax.contourf(GX, GZ, np.clip(gcp, -1.6, 1.0), levels=np.linspace(-1.6, 1.0, 27), cmap="RdBu_r", extend="both")
        ax.contour(GX, GZ, gcp, levels=[-1.2, -0.8, -0.4, 0.0, 0.4, 0.8], colors="k", linewidths=0.35, alpha=0.45)
        ax.add_patch(Polygon(poly, closed=True, facecolor="#2b2d42", edgecolor="black", linewidth=0.9, zorder=5))
        ax.set_title(title, fontweight="bold")
        ax.set_aspect("equal")
        if idx >= 3:
            ax.set_xlabel("Axial station $x$ (m)")
        if idx % 3 == 0:
            ax.set_ylabel("Normal coord. $z$ (m)")
    cbar = fig.colorbar(cf_last, ax=axes.ravel().tolist(), shrink=0.88, pad=0.02)
    cbar.set_label(r"Pressure coefficient $C_p = p / (\frac{1}{2}\rho U_\infty^2)$")
    fig.suptitle(r"OpenFOAM 14 Symmetry-Plane Pressure Field ($k\text{-}\omega$ SST, $U_\infty = 20\text{ m/s}$, $Re_D = 1.33\times10^6$)", fontsize=12.5, fontweight="bold", y=0.99)
    fig.savefig(FIG_DIR / "fig1_pressure_contours.pdf", bbox_inches="tight")
    fig.savefig(FIG_DIR / "fig1_pressure_contours.png", bbox_inches="tight")
    plt.close(fig)

    # Interactive Plotly Figure (2x3)
    pfig = make_subplots(rows=2, cols=3, subplot_titles=[lbl for _, lbl in avail[:6]],
                         horizontal_spacing=0.05, vertical_spacing=0.11,
                         shared_xaxes=True, shared_yaxes=True)
    for idx, (cname, title) in enumerate(avail[:6]):
        r, c = idx // 3 + 1, idx % 3 + 1
        x, z, cp, ux, uz = load_slice_xy(cname)
        gx, gz, GX, GZ, gcp, _, _ = make_grid(x, z, cp, ux, uz, nx=150, nz=110, xlim=(-2.0, 10.0), zlim=(-3.0, 4.5))
        pfig.add_trace(go.Contour(
            x=gx, y=gz, z=np.clip(gcp, -1.6, 1.0),
            colorscale="RdBu_r", zmin=-1.6, zmax=1.0,
            contours=dict(start=-1.6, end=1.0, size=0.1, showlines=False),
            colorbar=dict(title="Cp", len=0.85) if idx == 0 else None,
            showscale=(idx == 0), name=title,
            hovertemplate="x=%{x:.2f} m<br>z=%{y:.2f} m<br>Cp=%{z:.3f}<extra></extra>",
        ), row=r, col=c)
        pfig.add_trace(go.Scatter(
            x=poly[:, 0], y=poly[:, 1], fill="toself",
            fillcolor="#2b2d42", line=dict(color="black", width=1.2),
            showlegend=False, hoverinfo="skip",
        ), row=r, col=c)
        pfig.update_yaxes(scaleanchor=f"x{'' if idx==0 else idx+1}", scaleratio=1, row=r, col=c)
    pfig.update_layout(
        title="Figure 1 — OpenFOAM 14 Pressure Coefficient Contours (Tail-First Descent, U = 20 m/s)",
        template="plotly_white", height=720, width=1240,
    )
    pfig.write_html(str(FIG_DIR / "fig1_pressure_contours.html"), include_plotlyjs="cdn")
    return pfig


# ------------------- FIGURE 2: VELOCITY & STREAMLINES ------------------------
def make_fig2_velocity() -> go.Figure:
    cases = [("a00_u20", "α = 0° (Blunt Base Stagnation & Wake)"),
             ("a12_u20", "α = 12° (Asymmetric Leeward Separation)"),
             ("a30_u20", "α = 30° (Strong Crossflow Separation)"),
             ("a90_u20", "α = 90° (Bluff-Cylinder Crossflow Wake)")]
    avail = [(c, lbl) for c, lbl in cases if (SWEEP_RAW / c / "postProcessing" / "cutPlaneSym").exists()]
    poly = rocket_polygon_xz()

    fig, axes = plt.subplots(2, 2, figsize=(12.2, 7.2), sharex=True, sharey=True)
    axes_flat = axes.ravel()
    cf_last = None
    for idx, (cname, title) in enumerate(avail[:4]):
        ax = axes_flat[idx]
        x, z, cp, ux, uz = load_slice_xy(cname)
        gx, gz, GX, GZ, _, gux, guz = make_grid(x, z, cp, ux, uz, nx=220, nz=160, xlim=(-2.2, 10.5), zlim=(-3.2, 4.8))
        umag = np.hypot(gux, guz)
        cf_last = ax.contourf(GX, GZ, np.clip(umag, 0.0, 1.55), levels=np.linspace(0.0, 1.55, 32), cmap="viridis", extend="max")
        ax.streamplot(gx, gz, np.nan_to_num(gux, nan=0.0), np.nan_to_num(guz, nan=0.0),
                      color="white", linewidth=0.65, density=1.15, arrowsize=0.7)
        ax.add_patch(Polygon(poly, closed=True, facecolor="#1a1a2e", edgecolor="white", linewidth=0.9, zorder=5))
        ax.set_title(title, fontweight="bold")
        ax.set_aspect("equal")
        if idx >= 2:
            ax.set_xlabel("Axial station $x$ (m)")
        if idx % 2 == 0:
            ax.set_ylabel("Normal coord. $z$ (m)")
    cbar = fig.colorbar(cf_last, ax=axes.ravel().tolist(), shrink=0.88, pad=0.02)
    cbar.set_label(r"Normalized velocity magnitude $|\mathbf{U}| / U_\infty$")
    fig.suptitle(r"OpenFOAM 14 Velocity Magnitude & Streamlines ($k\text{-}\omega$ SST, $U_\infty = 20\text{ m/s}$)", fontsize=12.5, fontweight="bold", y=0.99)
    fig.savefig(FIG_DIR / "fig2_velocity_flowfield.pdf", bbox_inches="tight")
    fig.savefig(FIG_DIR / "fig2_velocity_flowfield.png", bbox_inches="tight")
    plt.close(fig)

    pfig = make_subplots(rows=2, cols=2, subplot_titles=[lbl for _, lbl in avail[:4]],
                         horizontal_spacing=0.06, vertical_spacing=0.11,
                         shared_xaxes=True, shared_yaxes=True)
    for idx, (cname, title) in enumerate(avail[:4]):
        r, c = idx // 2 + 1, idx % 2 + 1
        x, z, cp, ux, uz = load_slice_xy(cname)
        gx, gz, GX, GZ, _, gux, guz = make_grid(x, z, cp, ux, uz, nx=150, nz=110, xlim=(-2.2, 10.5), zlim=(-3.2, 4.8))
        umag = np.hypot(gux, guz)
        pfig.add_trace(go.Contour(
            x=gx, y=gz, z=np.clip(umag, 0.0, 1.55),
            colorscale="Viridis", zmin=0.0, zmax=1.55,
            contours=dict(showlines=False),
            colorbar=dict(title="|U|/U∞", len=0.85) if idx == 0 else None,
            showscale=(idx == 0), name=title,
            hovertemplate="x=%{x:.2f} m<br>z=%{y:.2f} m<br>|U|/U∞=%{z:.3f}<extra></extra>",
        ), row=r, col=c)
        # Coarse quiver arrows for interactive vector visualization
        step_x, step_z = 9, 8
        qx = GX[::step_z, ::step_x].ravel()
        qz = GZ[::step_z, ::step_x].ravel()
        qu = gux[::step_z, ::step_x].ravel()
        qv = guz[::step_z, ::step_x].ravel()
        valid = np.isfinite(qu) & np.isfinite(qv) & (np.hypot(qu, qv) > 0.05)
        seg_x, seg_z = [], []
        scale = 0.55
        for xx, zz, uu, vv in zip(qx[valid], qz[valid], qu[valid], qv[valid]):
            m = max(0.25, math.hypot(uu, vv))
            seg_x.extend([xx, xx + scale * uu / m, None])
            seg_z.extend([zz, zz + scale * vv / m, None])
        pfig.add_trace(go.Scatter(
            x=seg_x, y=seg_z, mode="lines",
            line=dict(color="rgba(255,255,255,0.68)", width=1.1),
            showlegend=False, hoverinfo="skip",
        ), row=r, col=c)
        pfig.add_trace(go.Scatter(
            x=poly[:, 0], y=poly[:, 1], fill="toself",
            fillcolor="#1a1a2e", line=dict(color="white", width=1.1),
            showlegend=False, hoverinfo="skip",
        ), row=r, col=c)
        pfig.update_yaxes(scaleanchor=f"x{'' if idx==0 else idx+1}", scaleratio=1, row=r, col=c)
    pfig.update_layout(
        title="Figure 2 — OpenFOAM 14 Velocity Magnitude & Flow Vectors (Tail-First Descent, U = 20 m/s)",
        template="plotly_white", height=740, width=1180,
    )
    pfig.write_html(str(FIG_DIR / "fig2_velocity_flowfield.html"), include_plotlyjs="cdn")
    return pfig


# ------------------- FIGURE 3: AERO DATABASE & MESH STUDY --------------------
def make_fig3_aero_database() -> go.Figure:
    df_a = pd.read_csv(DATA / "aero_database.csv").sort_values("Alpha_deg")
    df_m = pd.read_csv(DATA / "mesh_independence_summary.csv")
    df_r = pd.read_csv(DATA / "aero_reynolds_check.csv").sort_values("Re_D")

    # Matplotlib static (2x3)
    fig, axes = plt.subplots(2, 3, figsize=(13.6, 7.6))
    a = df_a["Alpha_deg"]
    # Panel A: Body-frame CA, CN, Cm
    ax = axes[0, 0]
    ax.plot(a, df_a["CA"], "o-", color="#1f77b4", label=r"$C_A$ (axial)")
    ax.plot(a, df_a["CN"], "s-", color="#2ca02c", label=r"$C_N$ (normal)")
    ax.plot(a, df_a["Cm_OF"], "^-", color="#d62728", label=r"$C_m$ (about CG)")
    ax.axhline(0, color="k", lw=0.7)
    ax.set_xlabel(r"Tail-first angle of attack $\alpha$ (deg)")
    ax.set_ylabel("Coefficient (-)")
    ax.set_title("(a) Body-Frame Force & Moment Coefficients")
    ax.legend()

    # Panel B: Wind-frame CD, CL
    ax = axes[0, 1]
    ax.plot(a, df_a["CD"], "o-", color="#111111", label=r"$C_D$ (wind drag)")
    ax.plot(a, df_a["CL"], "s-", color="#e67e22", label=r"$C_L$ (wind lift)")
    ax.axhline(0, color="k", lw=0.7)
    ax.set_xlabel(r"Tail-first angle of attack $\alpha$ (deg)")
    ax.set_ylabel("Coefficient (-)")
    ax.set_title("(b) Wind-Frame Drag & Lift Coefficients")
    ax.legend()

    # Panel C: Center of pressure vs CG
    ax = axes[0, 2]
    valid_cp = df_a["x_cp_over_L"].notna()
    ax.plot(df_a.loc[valid_cp, "Alpha_deg"], df_a.loc[valid_cp, "x_cp_over_L"], "D-", color="#6f42c1", label=r"$x_{\mathrm{CP}}/L$")
    ax.axhline(2.55 / 6.0, color="#2b9348", ls="--", lw=1.5, label=r"$x_{\mathrm{CG}}/L = 0.425$")
    ax.set_xlabel(r"Tail-first angle of attack $\alpha$ (deg)")
    ax.set_ylabel(r"Normalized station $x/L$ (0=tail, 1=nose)")
    ax.set_title("(c) Center of Pressure vs. Nominal CG")
    ax.set_ylim(-0.1, 1.05)
    ax.legend()

    # Panel D: Pressure vs viscous axial share
    ax = axes[1, 0]
    ax.bar(np.arange(len(df_a)), df_a["CA_pressure"], label="Pressure $C_{A,p}$", color="#3b6f9f")
    ax.bar(np.arange(len(df_a)), df_a["CA_viscous"], bottom=df_a["CA_pressure"], label="Viscous $C_{A,v}$", color="#f4a261")
    ax.set_xticks(np.arange(len(df_a)))
    ax.set_xticklabels([f"{int(v)}°" for v in a], rotation=45, fontsize=8)
    ax.set_xlabel(r"Tail-first angle of attack $\alpha$ (deg)")
    ax.set_ylabel(r"Axial force coefficient $C_A$")
    ax.set_title("(d) Pressure vs. Viscous Decomposition")
    ax.legend()

    # Panel E: Mesh independence study
    ax = axes[1, 1]
    cells_k = df_m["Cells"] / 1000.0
    ax.plot(cells_k, df_m["CD"], "o-", color="#111111", label=r"$C_D$")
    ax.plot(cells_k, df_m["Cm_OF"], "^-", color="#d62728", label=r"$C_m$")
    ax.set_xscale("log")
    ax.minorticks_off()
    ax.set_xticks(cells_k)
    ax.set_xticklabels([f"{m.title()}\n({int(c):,})" for m, c in zip(df_m["Mesh"], df_m["Cells"])], fontsize=8)
    ax.set_xlim(cells_k.min() * 0.65, cells_k.max() * 1.5)
    ax.set_xlabel("Mesh level (cells, log scale)")
    ax.set_ylabel("Coefficient at $\\alpha=6^\\circ$")
    ax.set_title("(e) Mesh Independence Study ($U=20$ m/s)")
    ax.legend()

    # Panel F: Reynolds-number sensitivity
    ax = axes[1, 2]
    ax.plot(df_r["Re_D"] / 1e6, df_r["CD"], "o-", color="#111111", label=r"$C_D$")
    ax.plot(df_r["Re_D"] / 1e6, df_r["Cm_OF"], "^-", color="#d62728", label=r"$C_m$")
    ax.set_xlabel(r"Reynolds number $Re_D \times 10^{-6}$")
    ax.set_ylabel(r"Coefficient at $\alpha=6^\circ$")
    ax.set_title("(f) Reynolds-Number Check ($U=5$–$30$ m/s)")
    ax.legend()

    fig.suptitle(r"OpenFOAM 14 Aerodynamic Database & Verification Summary ($L = 6\text{ m}, D = 1\text{ m}, S_{\mathrm{ref}} = 0.7854\text{ m}^2$)", fontsize=12.5, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(FIG_DIR / "fig3_aero_database.pdf", bbox_inches="tight")
    fig.savefig(FIG_DIR / "fig3_aero_database.png", bbox_inches="tight")
    plt.close(fig)

    # Interactive Plotly
    pfig = make_subplots(rows=2, cols=2, subplot_titles=(
        "Body-Frame Coefficients (CA, CN, Cm vs α)",
        "Wind-Frame Coefficients (CD, CL vs α)",
        "Mesh Independence (α = 6°, U = 20 m/s)",
        "Reynolds-Number Check (α = 6°)",
    ))
    pfig.add_trace(go.Scatter(x=a, y=df_a["CA"], mode="lines+markers", name="CA (axial)", line=dict(color="#1f77b4")), row=1, col=1)
    pfig.add_trace(go.Scatter(x=a, y=df_a["CN"], mode="lines+markers", name="CN (normal)", line=dict(color="#2ca02c")), row=1, col=1)
    pfig.add_trace(go.Scatter(x=a, y=df_a["Cm_OF"], mode="lines+markers", name="Cm (CG=2.55 m)", line=dict(color="#d62728")), row=1, col=1)
    pfig.add_trace(go.Scatter(x=a, y=df_a["CD"], mode="lines+markers", name="CD", line=dict(color="#111111")), row=1, col=2)
    pfig.add_trace(go.Scatter(x=a, y=df_a["CL"], mode="lines+markers", name="CL", line=dict(color="#e67e22")), row=1, col=2)
    pfig.add_trace(go.Scatter(x=df_m["Cells"], y=df_m["CD"], mode="lines+markers+text", text=df_m["Mesh"], textposition="top center", name="CD (mesh)", line=dict(color="#111111"), showlegend=False), row=2, col=1)
    pfig.add_trace(go.Scatter(x=df_m["Cells"], y=df_m["Cm_OF"], mode="lines+markers", name="Cm (mesh)", line=dict(color="#d62728"), showlegend=False), row=2, col=1)
    pfig.add_trace(go.Scatter(x=df_r["Re_D"] / 1e6, y=df_r["CD"], mode="lines+markers", name="CD (Re)", line=dict(color="#111111"), showlegend=False), row=2, col=2)
    pfig.add_trace(go.Scatter(x=df_r["Re_D"] / 1e6, y=df_r["Cm_OF"], mode="lines+markers", name="Cm (Re)", line=dict(color="#d62728"), showlegend=False), row=2, col=2)
    pfig.update_xaxes(title_text="α (deg)", row=1, col=1)
    pfig.update_xaxes(title_text="α (deg)", row=1, col=2)
    pfig.update_xaxes(title_text="Cells (log scale)", type="log", row=2, col=1)
    pfig.update_xaxes(title_text="Re_D (×10⁶)", row=2, col=2)
    pfig.update_layout(title="Figure 3 — OpenFOAM 14 Aerodynamic Coefficient Database & Verification", template="plotly_white", height=740, width=1160)
    pfig.write_html(str(FIG_DIR / "fig3_aero_database.html"), include_plotlyjs="cdn")
    return pfig


# ------------------- FIGURE 4: TRAJECTORIES & AERO FORCES --------------------
def make_fig4_trajectories() -> go.Figure:
    df_t = pd.read_csv(DATA / "representative_coupled_trajectories.csv")
    conds = [
        ("exp3_wind_no_aero", "PID", "PID — No Aero", PID_NO_AERO, "--"),
        ("exp3_wind_no_aero", "LQR", "LQR — No Aero", LQR_NO_AERO, "--"),
        ("exp3_wind_cfd_aero", "PID", "PID — CFD Aero", PID_COLOR, "-"),
        ("exp3_wind_cfd_aero", "LQR", "LQR — CFD Aero", LQR_COLOR, "-"),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(12.2, 7.6))
    for cond, ctrl, label, col, ls in conds:
        sub = df_t[(df_t["Condition"] == cond) & (df_t["Controller"] == ctrl)]
        axes[0, 0].plot(sub["x_m"], sub["z_m"], color=col, ls=ls, lw=1.8, label=label)
        axes[0, 1].plot(sub["Time_s"], np.degrees(sub["theta_rad"]), color=col, ls=ls, lw=1.6, label=label)
        if cond == "exp3_wind_cfd_aero":
            axes[1, 0].plot(sub["Time_s"], sub["Alpha_deg"], color=col, lw=1.6, label=label)
            axes[1, 1].plot(sub["Time_s"], sub["Ma_Nm"], color=col, lw=1.6, label=f"{ctrl} — $M_a$ (N·m)")
            axes[1, 1].plot(sub["Time_s"], sub["Fa_x_N"], color=col, ls=":", lw=1.4, label=f"{ctrl} — $F_{{a,x}}$ (N)")
    axes[0, 0].set_xlabel("Cross-range $x$ (m)"); axes[0, 0].set_ylabel("Altitude $z$ (m)")
    axes[0, 0].set_title("(a) Descent Path (Trial 1, Physical Wind)"); axes[0, 0].legend(fontsize=8)
    axes[0, 1].set_xlabel("Time (s)"); axes[0, 1].set_ylabel("Pitch $\\theta$ (deg)")
    axes[0, 1].set_title("(b) Pitch Attitude History"); axes[0, 1].legend(fontsize=8)
    axes[1, 0].set_xlabel("Time (s)"); axes[1, 0].set_ylabel(r"Tail-first AoA $\alpha$ (deg)")
    axes[1, 0].set_title("(c) Instantaneous Angle of Attack (CFD Aero)"); axes[1, 0].legend(fontsize=8)
    axes[1, 1].set_xlabel("Time (s)"); axes[1, 1].set_ylabel("Force (N) / Moment (N·m)")
    axes[1, 1].set_title("(d) Aerodynamic Lateral Force & Pitching Moment"); axes[1, 1].legend(fontsize=8)
    fig.suptitle("Representative Paired Descent Trajectory: Case A (No Aero) vs. Case B (CFD Aero)", fontsize=12.5, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(FIG_DIR / "fig4_trajectories.pdf", bbox_inches="tight")
    fig.savefig(FIG_DIR / "fig4_trajectories.png", bbox_inches="tight")
    plt.close(fig)

    pfig = make_subplots(rows=2, cols=2, subplot_titles=(
        "Cross-Range vs Altitude (Trial 1)",
        "Pitch Angle θ(t)",
        "Tail-First Angle of Attack α(t) [CFD Aero]",
        "Aerodynamic Force Fa,x & Moment Ma [CFD Aero]",
    ))
    for cond, ctrl, label, col, ls in conds:
        sub = df_t[(df_t["Condition"] == cond) & (df_t["Controller"] == ctrl)]
        dash = "dash" if ls == "--" else "solid"
        pfig.add_trace(go.Scatter(x=sub["x_m"], y=sub["z_m"], mode="lines", name=label, line=dict(color=col, dash=dash, width=2.2)), row=1, col=1)
        pfig.add_trace(go.Scatter(x=sub["Time_s"], y=np.degrees(sub["theta_rad"]), mode="lines", name=label, showlegend=False, line=dict(color=col, dash=dash, width=2.0)), row=1, col=2)
        if cond == "exp3_wind_cfd_aero":
            pfig.add_trace(go.Scatter(x=sub["Time_s"], y=sub["Alpha_deg"], mode="lines", name=f"{ctrl} α", showlegend=False, line=dict(color=col, width=2.0)), row=2, col=1)
            pfig.add_trace(go.Scatter(x=sub["Time_s"], y=sub["Ma_Nm"], mode="lines", name=f"{ctrl} Ma (N·m)", line=dict(color=col, width=2.0)), row=2, col=2)
            pfig.add_trace(go.Scatter(x=sub["Time_s"], y=sub["Fa_x_N"], mode="lines", name=f"{ctrl} Fa,x (N)", line=dict(color=col, dash="dot", width=1.8)), row=2, col=2)
    pfig.update_xaxes(title_text="x (m)", row=1, col=1); pfig.update_yaxes(title_text="Altitude z (m)", row=1, col=1)
    pfig.update_xaxes(title_text="Time (s)", row=1, col=2); pfig.update_yaxes(title_text="Pitch θ (deg)", row=1, col=2)
    pfig.update_xaxes(title_text="Time (s)", row=2, col=1); pfig.update_yaxes(title_text="α (deg)", row=2, col=1)
    pfig.update_xaxes(title_text="Time (s)", row=2, col=2); pfig.update_yaxes(title_text="N / N·m", row=2, col=2)
    pfig.update_layout(title="Figure 4 — Paired Descent Trajectories & Aerodynamic Loads (Case A vs Case B)", template="plotly_white", height=740, width=1160)
    pfig.write_html(str(FIG_DIR / "fig4_trajectories.html"), include_plotlyjs="cdn")
    return pfig


# ------------------- FIGURE 5: STATISTICAL COMPARISON ------------------------
def make_fig5_statistics() -> go.Figure:
    df_tr = pd.read_csv(DATA / "coupled_trials_all.csv")
    df_ws = pd.read_csv(DATA / "wind_speed_sensitivity_cfd.csv")
    df_uc = pd.read_csv(DATA / "aero_uncertainty_sensitivity.csv")

    exp3 = df_tr[df_tr["Condition"].isin(["exp3_wind_no_aero", "exp3_wind_cfd_aero"])].copy()
    exp3["Label"] = exp3["Controller"] + "\n" + np.where(exp3["AeroOn"], "CFD Aero", "No Aero")
    order = ["PID\nNo Aero", "PID\nCFD Aero", "LQR\nNo Aero", "LQR\nCFD Aero"]
    palette = [PID_NO_AERO, PID_COLOR, LQR_NO_AERO, LQR_COLOR]

    fig, axes = plt.subplots(2, 3, figsize=(13.8, 7.8))
    for ax, col, title, yl in [
        (axes[0, 0], "LandingError_m", "(a) Landing Error (n=300 pairs)", "Absolute error $|x|$ (m)"),
        (axes[0, 1], "TouchdownVelocity_m_s", "(b) Touchdown Speed (n=300 pairs)", "Speed (m/s)"),
        (axes[0, 2], "TouchdownTilt_deg", "(c) Touchdown Tilt (n=300 pairs)", "Tilt (deg)"),
        (axes[1, 0], "MaxAbsUnwrappedPitch_deg", "(d) Max Unwrapped Pitch (n=300 pairs)", "Max $|\\theta|$ (deg)"),
    ]:
        data_list = [exp3.loc[exp3["Label"] == lbl, col].dropna().values for lbl in order]
        bp = ax.boxplot(data_list, patch_artist=True, showfliers=False, widths=0.58)
        for patch, color in zip(bp["boxes"], palette):
            patch.set_facecolor(color); patch.set_alpha(0.85)
        for med in bp["medians"]:
            med.set_color("black"); med.set_linewidth(1.3)
        ax.set_xticks([1, 2, 3, 4]); ax.set_xticklabels(order, fontsize=8.2)
        ax.set_ylabel(yl); ax.set_title(title)

    # Panel E: Wind-speed sensitivity with Wilson 95% CIs (n=100 pairs/level!)
    ax = axes[1, 1]
    for ctrl, col in [("PID", PID_COLOR), ("LQR", LQR_COLOR)]:
        sub = df_ws[df_ws["Controller"] == ctrl].sort_values("MeanWindSpeed_m_s")
        y = sub["SuccessRate_pct"].to_numpy()
        yerr_lo = np.maximum(0.0, y - sub["SuccessRate_Wilson95_low"].to_numpy())
        yerr_hi = np.maximum(0.0, sub["SuccessRate_Wilson95_high"].to_numpy() - y)
        ax.errorbar(sub["MeanWindSpeed_m_s"], y, yerr=[yerr_lo, yerr_hi],
                    fmt="o-", color=col, capsize=3.5, lw=1.9, label=ctrl)
    ax.set_xlabel("Mean crosswind speed $V_w$ (m/s)")
    ax.set_ylabel("Successful landings (%)")
    ax.set_ylim(0, 105)
    ax.set_title("(e) Crosswind Sensitivity ($n=100$/level)")
    ax.legend()

    # Panel F: Aero-scale & CG-shift uncertainty
    ax = axes[1, 2]
    u_order = ["exp6_aero_0.5x", "exp6_aero_1.0x", "exp6_aero_1.5x", "exp6_cg_minus_0.25m", "exp6_cg_plus_0.25m"]
    u_lbls = ["0.5×\nAero", "1.0×\nAero", "1.5×\nAero", "CG\n-0.25 m", "CG\n+0.25 m"]
    xpos = np.arange(len(u_order))
    w = 0.36
    for j, (ctrl, col) in enumerate([("PID", PID_COLOR), ("LQR", LQR_COLOR)]):
        vals = [df_uc.loc[(df_uc["Condition"] == u) & (df_uc["Controller"] == ctrl), "LandingError_m_mean"].iloc[0] for u in u_order]
        ax.bar(xpos + (j - 0.5) * w, vals, width=w, color=col, label=ctrl, edgecolor="black", lw=0.6)
    ax.set_xticks(xpos); ax.set_xticklabels(u_lbls, fontsize=8.0)
    ax.set_ylabel("Mean landing error (m)")
    ax.set_title("(f) Aero & CG Uncertainty ($n=100$ pairs)")
    ax.legend()

    fig.suptitle("Statistical Controller Comparison: 2×2 Factorial, Wind-Speed & Uncertainty Studies", fontsize=12.5, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(FIG_DIR / "fig5_controller_comparison.pdf", bbox_inches="tight")
    fig.savefig(FIG_DIR / "fig5_controller_comparison.png", bbox_inches="tight")
    plt.close(fig)

    # Interactive Plotly
    pfig = make_subplots(rows=2, cols=3, subplot_titles=(
        "Landing Error |x| (m)", "Touchdown Speed (m/s)", "Touchdown Tilt (deg)",
        "Max Unwrapped Pitch (deg)", "Crosswind Sensitivity w/ CFD Aero (n=100)", "Aero-Scale & CG Uncertainty",
    ))
    for i, lbl in enumerate(order):
        sub = exp3[exp3["Label"] == lbl]
        for metric, r, c in [("LandingError_m", 1, 1), ("TouchdownVelocity_m_s", 1, 2),
                             ("TouchdownTilt_deg", 1, 3), ("MaxAbsUnwrappedPitch_deg", 2, 1)]:
            pfig.add_trace(go.Box(
                y=sub[metric], name=lbl.replace("\n", " "),
                marker_color=palette[i], boxmean="sd", showlegend=(r == 1 and c == 1),
            ), row=r, col=c)
    for ctrl, col in [("PID", PID_COLOR), ("LQR", LQR_COLOR)]:
        sub = df_ws[df_ws["Controller"] == ctrl].sort_values("MeanWindSpeed_m_s")
        y = sub["SuccessRate_pct"]
        pfig.add_trace(go.Scatter(
            x=sub["MeanWindSpeed_m_s"], y=y, mode="lines+markers", name=f"{ctrl} (wind sweep)",
            line=dict(color=col, width=2.2), showlegend=False,
            error_y=dict(type="data", symmetric=False,
                         array=sub["SuccessRate_Wilson95_high"] - y,
                         arrayminus=y - sub["SuccessRate_Wilson95_low"]),
        ), row=2, col=2)
        vals = [df_uc.loc[(df_uc["Condition"] == u) & (df_uc["Controller"] == ctrl), "LandingError_m_mean"].iloc[0] for u in u_order]
        pfig.add_trace(go.Bar(x=[l.replace("\n", " ") for l in u_lbls], y=vals, name=ctrl, marker_color=col, showlegend=False), row=2, col=3)
    pfig.update_yaxes(title_text="Success (%)", range=[0, 105], row=2, col=2)
    pfig.update_xaxes(title_text="Mean crosswind (m/s)", row=2, col=2)
    pfig.update_yaxes(title_text="Mean error (m)", row=2, col=3)
    pfig.update_layout(title="Figure 5 — Statistical PID vs LQR Comparison (OpenFOAM 14 CFD-Coupled Study)", template="plotly_white", height=780, width=1320, barmode="group")
    pfig.write_html(str(FIG_DIR / "fig5_controller_comparison.html"), include_plotlyjs="cdn")
    return pfig


def make_unified_dashboard() -> None:
    """Create one clean tabbed index HTML linking all interactive Plotly figures & key summary tables."""
    df_sum = pd.read_csv(DATA / "coupled_summary_all.csv")
    df_paired = pd.read_csv(DATA / "coupled_paired_comparisons.csv")
    df_mesh = pd.read_csv(DATA / "mesh_independence_summary.csv")
    df_aero = pd.read_csv(DATA / "aero_database.csv")

    key_conds = ["exp1_baseline_ou_no_aero", "exp2_calm_no_aero", "exp2_calm_cfd_aero", "exp3_wind_no_aero", "exp3_wind_cfd_aero"]
    sub_sum = df_sum[df_sum["Condition"].isin(key_conds)][[
        "Condition", "Controller", "Successes", "Runs", "SuccessRate_pct",
        "LandingError_m_mean", "TouchdownVelocity_m_s_mean", "TouchdownTilt_deg_mean",
        "PropellantUsed_kg_mean", "MaxAbsUnwrappedPitch_deg_mean", "GimbalSaturation_pct_mean",
        "MaxAlpha_deg_mean", "MaxAeroForce_N_mean", "MaxAeroMoment_Nm_mean",
    ]].round(3)

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>CFD-Informed Planar Rocket Landing Study — Interactive Dashboard</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 0; background: #f4f6f9; color: #1b2430; }}
  header {{ background: linear-gradient(120deg, #102a43, #1769aa); color: #fff; padding: 24px 32px; }}
  header h1 {{ margin: 0 0 6px 0; font-size: 24px; }}
  header p {{ margin: 0; opacity: 0.9; font-size: 14px; }}
  main {{ max-width: 1360px; margin: 22px auto; padding: 0 20px 40px 20px; }}
  .tabs {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }}
  .tab {{ padding: 10px 16px; border: 1px solid #cbd5e1; background: #fff; border-radius: 6px; cursor: pointer; font-weight: 600; color: #334155; }}
  .tab.active {{ background: #1769aa; color: #fff; border-color: #1769aa; }}
  .panel {{ display: none; background: #fff; border-radius: 8px; box-shadow: 0 2px 8px rgba(15,23,42,0.08); padding: 16px; }}
  .panel.active {{ display: block; }}
  iframe {{ width: 100%; height: 780px; border: none; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 12.5px; margin-top: 10px; }}
  th, td {{ border: 1px solid #e2e8f0; padding: 6px 8px; text-align: right; }}
  th {{ background: #eff6ff; text-align: center; font-weight: 600; }}
  td:first-child, td:nth-child(2) {{ text-align: left; font-weight: 500; }}
  h2 {{ font-size: 18px; margin: 8px 0; color: #102a43; }}
</style>
</head>
<body>
<header>
  <h1>OpenFOAM 14 CFD-Informed Planar Rocket Landing Study</h1>
  <p>Cascade PID vs. Hover-Linearized Discrete-Time LQR | Representative VTVL Rocket (L = 6.0 m, D = 1.0 m, k-ω SST RANS, α = 0°–90°)</p>
</header>
<main>
  <div class="tabs">
    <button class="tab active" onclick="show(0)">Overview &amp; Tables</button>
    <button class="tab" onclick="show(1)">Fig 1: Pressure (Cp)</button>
    <button class="tab" onclick="show(2)">Fig 2: Velocity Field</button>
    <button class="tab" onclick="show(3)">Fig 3: Aero Database</button>
    <button class="tab" onclick="show(4)">Fig 4: Trajectories</button>
    <button class="tab" onclick="show(5)">Fig 5: Statistics</button>
    <button class="tab" onclick="show(6)">3-D Rocket STL</button>
  </div>
  <div class="panel active" id="p0">
    <h2>Key Paired Experiment Outcomes (n = 300 matched trials per condition)</h2>
    {sub_sum.to_html(index=False)}
    <h2 style="margin-top:22px;">OpenFOAM 14 Mesh Independence Study (U = 20 m/s, α = 6°)</h2>
    {df_mesh[["Mesh","Cells","solve_time_s","CD","CA","CN","Cm_OF","yPlus_avg","CD_diff_vs_fine_pct","Cm_diff_vs_fine_pct"]].round(4).to_html(index=False)}
    <h2 style="margin-top:22px;">OpenFOAM 14 Aerodynamic Database (U = 20 m/s, Re_D = 1.33×10⁶)</h2>
    {df_aero[["Alpha_deg","CA","CN","Cm_OF","CD","CL","x_cp_over_L","viscous_drag_share_pct","yPlus_avg"]].round(4).to_html(index=False)}
  </div>
  <div class="panel" id="p1"><iframe src="fig1_pressure_contours.html"></iframe></div>
  <div class="panel" id="p2"><iframe src="fig2_velocity_flowfield.html"></iframe></div>
  <div class="panel" id="p3"><iframe src="fig3_aero_database.html"></iframe></div>
  <div class="panel" id="p4"><iframe src="fig4_trajectories.html"></iframe></div>
  <div class="panel" id="p5"><iframe src="fig5_controller_comparison.html"></iframe></div>
  <div class="panel" id="p6"><iframe src="../geometry/rocket_geometry_preview.html"></iframe></div>
</main>
<script>
function show(i) {{
  document.querySelectorAll('.tab').forEach((b, k) => b.classList.toggle('active', k === i));
  document.querySelectorAll('.panel').forEach((p, k) => p.classList.toggle('active', k === i));
}}
</script>
</body>
</html>
"""
    (FIG_DIR / "cfd_rocket_dashboard.html").write_text(html, encoding="utf-8")


def main() -> None:
    print("Generating Figure 1 (pressure contours)...")
    make_fig1_pressure()
    print("Generating Figure 2 (velocity & streamlines)...")
    make_fig2_velocity()
    print("Generating Figure 3 (aerodynamic database & mesh study)...")
    make_fig3_aero_database()
    print("Generating Figure 4 (trajectories & aero loads)...")
    make_fig4_trajectories()
    print("Generating Figure 5 (statistical comparison)...")
    make_fig5_statistics()
    print("Generating unified interactive HTML dashboard...")
    make_unified_dashboard()
    print(f"All figures saved to {FIG_DIR}")


if __name__ == "__main__":
    main()
