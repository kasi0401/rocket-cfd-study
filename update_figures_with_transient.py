#!/usr/bin/env python3
"""Update figures/ folder with the new full 3-D transient OpenFOAM sim results.

Updates:
  - figures/fig3_aero_database.{png,pdf,html}  (overlays gold-star 3-D transient alpha=90 check!)
  - figures/fig6_transient_crosswind.{png,pdf,html}  (new 4-panel transient evolution figure)
  - figures/rocket_vortex_shedding_hd.mp4 & vortex_shedding_hero_frame.png (copied from Openfoam sim results)
  - figures/cfd_rocket_dashboard.html  (adds Fig 6 tab + transient comparison table)
"""
from __future__ import annotations

import json
import math
import shutil
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Polygon
import numpy as np
import pandas as pd
from scipy.interpolate import griddata
import plotly.graph_objects as go
from plotly.subplots import make_subplots

ROOT = Path(r"C:\Users\susha\OneDrive\Desktop\rocket_cfd_study")
DATA = ROOT / "data"
FIGS = ROOT / "figures"
TRANS = ROOT / "Openfoam sim results"
FIGS.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(ROOT))
from generate_rocket_stl import build_rocket_profile

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["DejaVu Serif", "Times New Roman"],
    "font.size": 10,
    "axes.labelsize": 10.5,
    "axes.titlesize": 11.2,
    "xtick.labelsize": 9.2,
    "ytick.labelsize": 9.2,
    "legend.fontsize": 8.4,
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

U_INF = 20.0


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


def update_fig3(tsum: dict) -> None:
    """Re-render fig3_aero_database with gold-star markers for 3-D transient alpha=90 deg."""
    df_a = pd.read_csv(DATA / "aero_database.csv").sort_values("Alpha_deg")
    df_m = pd.read_csv(DATA / "mesh_independence_summary.csv")
    df_r = pd.read_csv(DATA / "aero_reynolds_check.csv").sort_values("Re_D")
    a = df_a["Alpha_deg"]

    fig, axes = plt.subplots(2, 3, figsize=(13.6, 7.6))
    # Panel A: Body-frame CA, CN, Cm + 3-D transient stars at 90 deg
    ax = axes[0, 0]
    ax.plot(a, df_a["CA"], "o-", color="#1f77b4", label=r"$C_A$ (steady half)")
    ax.plot(a, df_a["CN"], "s-", color="#2ca02c", label=r"$C_N$ (steady half)")
    ax.plot(a, df_a["Cm_OF"], "^-", color="#d62728", label=r"$C_m$ (steady half)")
    ax.scatter([90, 90, 90], [tsum["final_CA"], tsum["final_CN_CD"], tsum["final_Cm_OF"]],
               marker="*", s=165, color="#f59e0b", edgecolor="#111111", linewidth=0.7, zorder=8,
               label="3-D transient (t=2 s)")
    ax.axhline(0, color="k", lw=0.7)
    ax.set_xlabel(r"Tail-first angle of attack $\alpha$ (deg)")
    ax.set_ylabel("Coefficient (-)")
    ax.set_title("(a) Body-Frame Force & Moment Coefficients")
    ax.legend(fontsize=7.6, loc="upper left")

    # Panel B: Wind-frame CD, CL + 3-D transient CD star
    ax = axes[0, 1]
    ax.plot(a, df_a["CD"], "o-", color="#111111", label=r"$C_D$ (steady half)")
    ax.plot(a, df_a["CL"], "s-", color="#e67e22", label=r"$C_L$ (steady half)")
    ax.scatter([90], [tsum["final_CN_CD"]], marker="*", s=165, color="#f59e0b", edgecolor="#111111", linewidth=0.7, zorder=8,
               label="3-D transient $C_D$ (t=2 s)")
    ax.axhline(0, color="k", lw=0.7)
    ax.set_xlabel(r"Tail-first angle of attack $\alpha$ (deg)")
    ax.set_ylabel("Coefficient (-)")
    ax.set_title("(b) Wind-Frame Drag & Lift Coefficients")
    ax.legend(fontsize=7.8, loc="upper left")

    # Panel C: Center of pressure vs CG + 3-D transient star
    ax = axes[0, 2]
    valid_cp = df_a["x_cp_over_L"].notna()
    ax.plot(df_a.loc[valid_cp, "Alpha_deg"], df_a.loc[valid_cp, "x_cp_over_L"], "D-", color="#6f42c1", label=r"$x_{\mathrm{CP}}/L$ (steady)")
    ax.scatter([90], [tsum["final_x_cp_m"] / 6.0], marker="*", s=165, color="#f59e0b", edgecolor="#111111", linewidth=0.7, zorder=8,
               label=f"3-D transient ({tsum['final_x_cp_m']:.2f} m)")
    ax.axhline(2.55 / 6.0, color="#2b9348", ls="--", lw=1.5, label=r"$x_{\mathrm{CG}}/L = 0.425$")
    ax.axhline(2.951 / 6.0, color="#64748b", ls=":", lw=1.2, label=r"Centroid $x/L = 0.492$")
    ax.set_xlabel(r"Tail-first angle of attack $\alpha$ (deg)")
    ax.set_ylabel(r"Normalized station $x/L$ (0=tail, 1=nose)")
    ax.set_title("(c) Center of Pressure vs. Nominal CG")
    ax.set_ylim(-0.1, 1.05)
    ax.legend(fontsize=7.5, loc="upper left")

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
    ax.set_ylabel(r"Coefficient at $\alpha=6^\circ$")
    ax.set_title(r"(e) Mesh Independence Study ($U=20$ m/s)")
    ax.legend()

    # Panel F: Reynolds-number sensitivity
    ax = axes[1, 2]
    ax.plot(df_r["Re_D"] / 1e6, df_r["CD"], "o-", color="#111111", label=r"$C_D$")
    ax.plot(df_r["Re_D"] / 1e6, df_r["Cm_OF"], "^-", color="#d62728", label=r"$C_m$")
    ax.set_xlabel(r"Reynolds number $Re_D \times 10^{-6}$")
    ax.set_ylabel(r"Coefficient at $\alpha=6^\circ$")
    ax.set_title("(f) Reynolds-Number Check ($U=5$–$30$ m/s)")
    ax.legend()

    fig.suptitle(r"OpenFOAM 14 Aerodynamic Database & 3-D Transient Verification ($L=6\text{ m}, D=1\text{ m}, S_{\mathrm{ref}}=0.7854\text{ m}^2$)", fontsize=12.4, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(FIGS / "fig3_aero_database.pdf", bbox_inches="tight")
    fig.savefig(FIGS / "fig3_aero_database.png", bbox_inches="tight")
    plt.close(fig)

    # Interactive Plotly fig3
    pfig = make_subplots(rows=2, cols=2, subplot_titles=(
        "Body-Frame Coefficients (CA, CN, Cm vs α + 3-D Transient ★)",
        "Wind-Frame Coefficients (CD, CL vs α + 3-D Transient ★)",
        "Mesh Independence (α = 6°, U = 20 m/s)",
        "Reynolds-Number Check (α = 6°)",
    ))
    pfig.add_trace(go.Scatter(x=a, y=df_a["CA"], mode="lines+markers", name="CA (steady)", line=dict(color="#1f77b4")), row=1, col=1)
    pfig.add_trace(go.Scatter(x=a, y=df_a["CN"], mode="lines+markers", name="CN (steady)", line=dict(color="#2ca02c")), row=1, col=1)
    pfig.add_trace(go.Scatter(x=a, y=df_a["Cm_OF"], mode="lines+markers", name="Cm (steady)", line=dict(color="#d62728")), row=1, col=1)
    pfig.add_trace(go.Scatter(x=[90, 90, 90], y=[tsum["final_CA"], tsum["final_CN_CD"], tsum["final_Cm_OF"]],
                              mode="markers", name="3-D transient α=90° (t=2 s)",
                              marker=dict(symbol="star", size=14, color="#f59e0b", line=dict(color="#111111", width=1))), row=1, col=1)
    pfig.add_trace(go.Scatter(x=a, y=df_a["CD"], mode="lines+markers", name="CD (steady)", line=dict(color="#111111")), row=1, col=2)
    pfig.add_trace(go.Scatter(x=a, y=df_a["CL"], mode="lines+markers", name="CL (steady)", line=dict(color="#e67e22")), row=1, col=2)
    pfig.add_trace(go.Scatter(x=[90], y=[tsum["final_CN_CD"]], mode="markers", showlegend=False,
                              marker=dict(symbol="star", size=14, color="#f59e0b", line=dict(color="#111111", width=1))), row=1, col=2)
    pfig.add_trace(go.Scatter(x=df_m["Cells"], y=df_m["CD"], mode="lines+markers+text", text=df_m["Mesh"], textposition="top center", name="CD (mesh)", line=dict(color="#111111"), showlegend=False), row=2, col=1)
    pfig.add_trace(go.Scatter(x=df_m["Cells"], y=df_m["Cm_OF"], mode="lines+markers", name="Cm (mesh)", line=dict(color="#d62728"), showlegend=False), row=2, col=1)
    pfig.add_trace(go.Scatter(x=df_r["Re_D"] / 1e6, y=df_r["CD"], mode="lines+markers", name="CD (Re)", line=dict(color="#111111"), showlegend=False), row=2, col=2)
    pfig.add_trace(go.Scatter(x=df_r["Re_D"] / 1e6, y=df_r["Cm_OF"], mode="lines+markers", name="Cm (Re)", line=dict(color="#d62728"), showlegend=False), row=2, col=2)
    pfig.update_xaxes(title_text="α (deg)", row=1, col=1); pfig.update_xaxes(title_text="α (deg)", row=1, col=2)
    pfig.update_xaxes(title_text="Cells (log scale)", type="log", row=2, col=1); pfig.update_xaxes(title_text="Re_D (×10⁶)", row=2, col=2)
    pfig.update_layout(title="Figure 3 — OpenFOAM 14 Aerodynamic Database + Full 3-D Transient α=90° Check", template="plotly_white", height=740, width=1160)
    pfig.write_html(str(FIGS / "fig3_aero_database.html"), include_plotlyjs="cdn")


def make_fig6_transient(tsum: dict) -> None:
    """Publication-ready white-background 4-panel figure from Openfoam sim results."""
    df_t = pd.read_csv(DATA / "transient_alpha90_forces.csv")
    d_final = TRANS / "postProcessing" / "slicesAnim" / "2"
    x_arr = np.loadtxt(d_final / "xSlice.xy", comments="#")
    y_arr = np.loadtxt(d_final / "ySlice.xy", comments="#")

    # Grid xSlice (x = 2.80 m, YZ cross-section)
    gy = np.linspace(-2.4, 2.4, 170)
    gz_x = np.linspace(-1.4, 9.4, 240)
    GY, GZ_X = np.meshgrid(gy, gz_x)
    pts_x = np.column_stack([x_arr[:, 1], x_arr[:, 2]])
    uy = griddata(pts_x, x_arr[:, 5], (GY, GZ_X), method="linear")
    uz = griddata(pts_x, x_arr[:, 6], (GY, GZ_X), method="linear")
    cmask = (GY ** 2 + GZ_X ** 2) <= (0.505 ** 2)
    umag_x = np.where(cmask, np.nan, np.hypot(uy, uz) / U_INF)
    dy, dz = gy[1] - gy[0], gz_x[1] - gz_x[0]
    wx = np.where(cmask, np.nan, (np.gradient(np.nan_to_num(uz, nan=0.0), dy, axis=1) - np.gradient(np.nan_to_num(uy, nan=0.0), dz, axis=0)) / U_INF)

    # Grid ySlice (y = 0 m, XZ side profile)
    gx_y = np.linspace(-1.2, 7.2, 220)
    gz_y = np.linspace(-1.6, 8.6, 220)
    GX_Y, GZ_Y = np.meshgrid(gx_y, gz_y)
    pts_y = np.column_stack([y_arr[:, 0], y_arr[:, 2]])
    cp_y = griddata(pts_y, y_arr[:, 3] / (0.5 * U_INF ** 2), (GX_Y, GZ_Y), method="linear")
    cp_y = np.where(mask_rocket_xz(GX_Y, GZ_Y), np.nan, cp_y)
    poly_xz = rocket_poly_xz()

    fig = plt.figure(figsize=(13.2, 8.0), dpi=220)
    gs = fig.add_gridspec(2, 2, height_ratios=[1.35, 0.92], width_ratios=[0.95, 1.15], hspace=0.33, wspace=0.25)

    # Panel (a): xSlice velocity + vorticity contours
    ax1 = fig.add_subplot(gs[0, 0])
    im1 = ax1.contourf(GY, GZ_X, np.clip(umag_x, 0.0, 1.55), levels=np.linspace(0.0, 1.55, 32), cmap="viridis", extend="max")
    ax1.contour(GY, GZ_X, wx, levels=[-0.35, -0.18, 0.18, 0.35], colors=["#38bdf8", "#38bdf8", "#fb7185", "#fb7185"], linewidths=0.85)
    ax1.add_patch(Circle((0, 0), 0.50, facecolor="#1e293b", edgecolor="white", lw=1.2, zorder=5))
    cb1 = fig.colorbar(im1, ax=ax1, pad=0.025)
    cb1.set_label(r"$|\mathbf{U}| / U_\infty$")
    ax1.set_title("(a) Fuel-Tank Cross-Section (x = 2.80 m, t = 2.00 s)", fontweight="bold")
    ax1.set_xlabel("Side coordinate y (m)")
    ax1.set_ylabel("Downstream flow z (m)")
    ax1.set_aspect("equal")

    # Panel (b): ySlice pressure Cp
    ax2 = fig.add_subplot(gs[0, 1])
    im2 = ax2.contourf(GX_Y, GZ_Y, np.clip(cp_y, -1.5, 1.0), levels=np.linspace(-1.5, 1.0, 26), cmap="RdBu_r", extend="both")
    ax2.contour(GX_Y, GZ_Y, cp_y, levels=[-1.0, -0.5, 0.0, 0.4, 0.8], colors="k", linewidths=0.35, alpha=0.45)
    ax2.add_patch(Polygon(poly_xz, closed=True, facecolor="#1e293b", edgecolor="black", lw=1.0, zorder=5))
    cb2 = fig.colorbar(im2, ax=ax2, pad=0.025)
    cb2.set_label(r"Pressure coefficient $C_p$")
    ax2.set_title("(b) Rocket Side Profile (y = 0 m, t = 2.00 s)", fontweight="bold")
    ax2.set_xlabel("Axial station x (m, 0 = tail, 6 = nose)")
    ax2.set_ylabel("Downstream flow z (m)")
    ax2.set_aspect("equal")

    # Panel (c): Time history of Fz and Fy vs steady half-domain ref
    ax3 = fig.add_subplot(gs[1, 0])
    ax3.plot(df_t["Time_s"], df_t["Fz_N"], color="#1769aa", lw=2.0, label="3-D transient drag $F_z(t)$")
    ax3.axhline(tsum["steady_half_a90_Fz_N"], color="#1769aa", ls="--", lw=1.3, label=f"Steady half-domain ({tsum['steady_half_a90_Fz_N']:.0f} N)")
    ax3.plot(df_t["Time_s"], df_t["Fy_N"], color="#d1495b", lw=1.8, label="3-D transient side force $F_y(t)$")
    ax3.axhline(0, color="#64748b", lw=0.7)
    ax3.set_title("(c) Crosswind Force Evolution (251 samples)", fontweight="bold")
    ax3.set_xlabel("Simulation time t (s)")
    ax3.set_ylabel("Force (N)")
    ax3.legend(loc="right", fontsize=7.6)

    # Panel (d): Time history of My and Fx vs steady half-domain ref
    ax4 = fig.add_subplot(gs[1, 1])
    ax4.plot(df_t["Time_s"], df_t["My_Nm"], color="#d97706", lw=2.0, label="3-D transient moment $M_y(t)$")
    ax4.axhline(tsum["steady_half_a90_My_Nm"], color="#d97706", ls="--", lw=1.3, label=f"Steady half-domain ({tsum['steady_half_a90_My_Nm']:.0f} N·m)")
    ax4.plot(df_t["Time_s"], df_t["Fx_N"], color="#2b9348", lw=1.7, label="3-D transient axial $F_x(t)$ (→ −8 N)")
    ax4.axhline(tsum["steady_half_a90_Fx_N"], color="#2b9348", ls=":", lw=1.3, label=f"Steady half-domain $F_x$ ({tsum['steady_half_a90_Fx_N']:+.0f} N)")
    ax4.axhline(0, color="#64748b", lw=0.7)
    ax4.set_title("(d) Pitching Moment & Axial Force vs. Steady Case", fontweight="bold")
    ax4.set_xlabel("Simulation time t (s)")
    ax4.set_ylabel("Force (N) / Moment (N·m)")
    ax4.legend(loc="lower right", fontsize=7.5)

    fig.suptitle(r"Full 3-D Transient OpenFOAM 14 Crosswind Run ($\alpha=90^\circ$, $U_\infty=20$ m/s, 97,312 cells, PIMPLE $k\text{-}\omega$ SST)", fontsize=12.4, fontweight="bold", y=0.985)
    fig.savefig(FIGS / "fig6_transient_crosswind.pdf", bbox_inches="tight")
    fig.savefig(FIGS / "fig6_transient_crosswind.png", bbox_inches="tight")
    plt.close(fig)

    # Interactive Plotly fig6
    pfig = make_subplots(rows=2, cols=2, subplot_titles=(
        "Tank Cross-Section |U|/U∞ (x = 2.80 m, t = 2.00 s)",
        "Side Profile Pressure Cp (y = 0 m, t = 2.00 s)",
        "Crosswind Force History Fz(t) & Fy(t)",
        "Pitching Moment My(t) & Axial Force Fx(t)",
    ))
    pfig.add_trace(go.Contour(x=gy, y=gz_x, z=np.clip(umag_x, 0, 1.55), colorscale="Viridis", contours=dict(showlines=False),
                              colorbar=dict(title="|U|/U∞", len=0.42, y=0.8), name="|U|/U∞"), row=1, col=1)
    theta = np.linspace(0, 2 * math.pi, 64)
    pfig.add_trace(go.Scatter(x=0.5 * np.cos(theta), y=0.5 * np.sin(theta), fill="toself", fillcolor="#1e293b",
                              line=dict(color="white"), showlegend=False, hoverinfo="skip"), row=1, col=1)
    pfig.add_trace(go.Contour(x=gx_y, y=gz_y, z=np.clip(cp_y, -1.5, 1.0), colorscale="RdBu_r", zmin=-1.5, zmax=1.0,
                              contours=dict(showlines=False), colorbar=dict(title="Cp", len=0.42, y=0.8), name="Cp"), row=1, col=2)
    pfig.add_trace(go.Scatter(x=poly_xz[:, 0], y=poly_xz[:, 1], fill="toself", fillcolor="#1e293b",
                              line=dict(color="black"), showlegend=False, hoverinfo="skip"), row=1, col=2)
    pfig.add_trace(go.Scatter(x=df_t["Time_s"], y=df_t["Fz_N"], name="Fz (3-D transient)", line=dict(color="#1769aa", width=2.2)), row=2, col=1)
    pfig.add_trace(go.Scatter(x=[0, 2], y=[tsum["steady_half_a90_Fz_N"]] * 2, name="Fz (steady half)", line=dict(color="#1769aa", dash="dash")), row=2, col=1)
    pfig.add_trace(go.Scatter(x=df_t["Time_s"], y=df_t["Fy_N"], name="Fy (side force)", line=dict(color="#d1495b", width=2.0)), row=2, col=1)
    pfig.add_trace(go.Scatter(x=df_t["Time_s"], y=df_t["My_Nm"], name="My (3-D transient)", line=dict(color="#d97706", width=2.2)), row=2, col=2)
    pfig.add_trace(go.Scatter(x=[0, 2], y=[tsum["steady_half_a90_My_Nm"]] * 2, name="My (steady half)", line=dict(color="#d97706", dash="dash")), row=2, col=2)
    pfig.add_trace(go.Scatter(x=df_t["Time_s"], y=df_t["Fx_N"], name="Fx (3-D transient)", line=dict(color="#2b9348", width=1.8)), row=2, col=2)
    pfig.update_yaxes(scaleanchor="x", scaleratio=1, row=1, col=1)
    pfig.update_yaxes(scaleanchor="x2", scaleratio=1, row=1, col=2)
    pfig.update_xaxes(title_text="Time (s)", row=2, col=1); pfig.update_xaxes(title_text="Time (s)", row=2, col=2)
    pfig.update_layout(title="Figure 6 — Full 3-D Transient OpenFOAM 14 Crosswind Run (α = 90°, t = 0–2.00 s)", template="plotly_white", height=760, width=1240)
    pfig.write_html(str(FIGS / "fig6_transient_crosswind.html"), include_plotlyjs="cdn")


def update_dashboard(tsum: dict) -> None:
    df_sum = pd.read_csv(DATA / "coupled_summary_all.csv")
    df_mesh = pd.read_csv(DATA / "mesh_independence_summary.csv")
    df_aero = pd.read_csv(DATA / "aero_database.csv")
    key_conds = ["exp1_baseline_ou_no_aero", "exp2_calm_no_aero", "exp2_calm_cfd_aero", "exp3_wind_no_aero", "exp3_wind_cfd_aero"]
    sub_sum = df_sum[df_sum["Condition"].isin(key_conds)][[
        "Condition", "Controller", "Successes", "Runs", "SuccessRate_pct",
        "LandingError_m_mean", "TouchdownVelocity_m_s_mean", "TouchdownTilt_deg_mean",
        "PropellantUsed_kg_mean", "MaxAbsUnwrappedPitch_deg_mean", "GimbalSaturation_pct_mean",
        "MaxAlpha_deg_mean", "MaxAeroForce_N_mean", "MaxAeroMoment_Nm_mean",
    ]].round(3)

    cmp_df = pd.DataFrame([
        ["Axial Force Fx (N)", f"{tsum['steady_half_a90_Fx_N']:+.1f}", f"{tsum['final_Fx_N']:+.1f}", "Jump at 90° eliminated (~0)"],
        ["Axial Coeff. CA", f"{tsum['steady_half_a90_CA']:+.3f}", f"{tsum['final_CA']:+.3f}", "Near zero as expected"],
        ["Crosswind Drag Fz (N)", f"{tsum['steady_half_a90_Fz_N']:.1f}", f"{tsum['final_Fz_N']:.1f}", f"{tsum['diff_Fz_transient_vs_steady_pct']:+.1f}% (within 1.5× check)"],
        ["Crosswind CD = CN", f"{tsum['steady_half_a90_CN_CD']:.3f}", f"{tsum['final_CN_CD']:.3f}", f"Startup peak {tsum['startup_peak_Fz_N']:.0f} N at {tsum['startup_peak_Fz_t_s']:.2f} s"],
        ["Pitching Moment My (N·m)", f"{tsum['steady_half_a90_My_Nm']:.1f}", f"{tsum['final_My_Nm']:.1f}", f"{tsum['diff_My_transient_vs_steady_pct']:+.1f}% (same sign)"],
        ["Center of Pressure xCP (m)", f"{tsum['steady_half_a90_x_cp_m']:.3f}", f"{tsum['final_x_cp_m']:.3f}", "Within 3.8 cm of centroid (2.951 m)"],
        ["Lateral Force Fy (N)", "0 (wall-blocked)", f"{tsum['late_1s_Fy_min_N']:+.1f} to {tsum['late_1s_Fy_max_N']:+.1f} (t≥1 s)", f"Startup peak {tsum['peak_Fy_signed_N']:+.1f} N"],
    ], columns=["Metric (α = 90°, U = 20 m/s)", "Steady Half-Domain (52k)", "Full 3-D Transient (97k, t=2 s)", "Physical Note"])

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
  .tab {{ padding: 10px 14px; border: 1px solid #cbd5e1; background: #fff; border-radius: 6px; cursor: pointer; font-weight: 600; color: #334155; font-size: 13px; }}
  .tab.active {{ background: #1769aa; color: #fff; border-color: #1769aa; }}
  .panel {{ display: none; background: #fff; border-radius: 8px; box-shadow: 0 2px 8px rgba(15,23,42,0.08); padding: 16px; }}
  .panel.active {{ display: block; }}
  iframe {{ width: 100%; height: 780px; border: none; }}
  video {{ width: 100%; max-width: 1120px; display: block; margin: 0 auto; border-radius: 8px; background: #0b1220; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 12.5px; margin-top: 10px; }}
  th, td {{ border: 1px solid #e2e8f0; padding: 6px 8px; text-align: right; }}
  th {{ background: #eff6ff; text-align: center; font-weight: 600; }}
  td:first-child, td:nth-child(2) {{ text-align: left; font-weight: 500; }}
  h2 {{ font-size: 18px; margin: 14px 0 6px 0; color: #102a43; }}
</style>
</head>
<body>
<header>
  <h1>OpenFOAM 14 CFD-Informed Planar Rocket Landing Study (v2.1 — Steady + 3-D Transient)</h1>
  <p>Cascade PID vs. Hover-Linearized Discrete-Time LQR | 22 OpenFOAM 14 Runs (21 Steady + 1 Full 3-D Transient 100-Frame Run)</p>
</header>
<main>
  <div class="tabs">
    <button class="tab active" onclick="show(0)">Overview &amp; Tables</button>
    <button class="tab" onclick="show(1)">Fig 1: Pressure (Cp)</button>
    <button class="tab" onclick="show(2)">Fig 2: Velocity Field</button>
    <button class="tab" onclick="show(3)">Fig 3: Aero Database ★</button>
    <button class="tab" onclick="show(4)">Fig 4: Trajectories</button>
    <button class="tab" onclick="show(5)">Fig 5: Statistics</button>
    <button class="tab" onclick="show(6)">Fig 6: 3-D Transient</button>
    <button class="tab" onclick="show(7)">HD Wake Video</button>
    <button class="tab" onclick="show(8)">3-D Rocket STL</button>
  </div>
  <div class="panel active" id="p0">
    <h2>Steady Half-Domain vs. New Full 3-D Transient Verification (α = 90°, U = 20 m/s)</h2>
    {cmp_df.to_html(index=False)}
    <h2>Key Paired Experiment Outcomes (n = 300 matched trials per condition)</h2>
    {sub_sum.to_html(index=False)}
    <h2>OpenFOAM 14 Mesh Independence Study (U = 20 m/s, α = 6°)</h2>
    {df_mesh[["Mesh","Cells","solve_time_s","CD","CA","CN","Cm_OF","yPlus_avg","CD_diff_vs_fine_pct","Cm_diff_vs_fine_pct"]].round(4).to_html(index=False)}
    <h2>OpenFOAM 14 Steady Aerodynamic Database (U = 20 m/s, Re_D = 1.33×10⁶)</h2>
    {df_aero[["Alpha_deg","CA","CN","Cm_OF","CD","CL","x_cp_over_L","viscous_drag_share_pct","yPlus_avg"]].round(4).to_html(index=False)}
  </div>
  <div class="panel" id="p1"><iframe src="fig1_pressure_contours.html"></iframe></div>
  <div class="panel" id="p2"><iframe src="fig2_velocity_flowfield.html"></iframe></div>
  <div class="panel" id="p3"><iframe src="fig3_aero_database.html"></iframe></div>
  <div class="panel" id="p4"><iframe src="fig4_trajectories.html"></iframe></div>
  <div class="panel" id="p5"><iframe src="fig5_controller_comparison.html"></iframe></div>
  <div class="panel" id="p6"><iframe src="fig6_transient_crosswind.html"></iframe></div>
  <div class="panel" id="p7"><h2 style="text-align:center;">Full 3-D Transient OpenFOAM 14 Crosswind Simulation (100 Real Frames, 1920×1080)</h2><video controls loop src="rocket_vortex_shedding_hd.mp4"></video></div>
  <div class="panel" id="p8"><iframe src="../geometry/rocket_geometry_preview.html"></iframe></div>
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
    (FIGS / "cfd_rocket_dashboard.html").write_text(html, encoding="utf-8")


def main() -> None:
    tsum = json.loads((DATA / "transient_alpha90_summary.json").read_text(encoding="utf-8"))
    print("Updating fig3_aero_database with 3-D transient alpha=90 check...")
    update_fig3(tsum)
    print("Creating fig6_transient_crosswind (PNG, PDF, HTML)...")
    make_fig6_transient(tsum)
    print("Copying HD MP4 & hero still into figures/...")
    shutil.copy2(TRANS / "rocket_vortex_shedding_hd.mp4", FIGS / "rocket_vortex_shedding_hd.mp4")
    shutil.copy2(TRANS / "vortex_shedding_hero_frame.png", FIGS / "vortex_shedding_hero_frame.png")
    print("Updating cfd_rocket_dashboard.html...")
    update_dashboard(tsum)
    print("DONE updating figures/ folder!")


if __name__ == "__main__":
    main()
