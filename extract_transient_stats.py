#!/usr/bin/env python3
"""Extract exact transient 3-D OpenFOAM stats and compare against steady alpha=90 deg."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
from docx import Document

ROOT = Path(r"C:\Users\susha\OneDrive\Desktop\rocket_cfd_study")
FORCE_PATH = ROOT / "Openfoam sim results" / "postProcessing" / "forcesBody" / "0" / "forces.dat"
OUT_JSON = ROOT / "data" / "transient_alpha90_summary.json"
OUT_CSV = ROOT / "data" / "transient_alpha90_forces.csv"

NUM_RE = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


def main() -> None:
    rows = []
    for line in FORCE_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        nums = [float(x) for x in NUM_RE.findall(s)]
        if len(nums) >= 13:
            t = nums[0]
            fx_p, fy_p, fz_p = nums[1], nums[2], nums[3]
            fx_v, fy_v, fz_v = nums[4], nums[5], nums[6]
            my_p, my_v = nums[8], nums[11]
            rows.append([
                t, fx_p + fx_v, fy_p + fy_v, fz_p + fz_v,
                fz_p, fz_v, my_p + my_v, my_p, my_v,
            ])
    cols = ["Time_s", "Fx_N", "Fy_N", "Fz_N", "Fz_pressure_N", "Fz_viscous_N", "My_Nm", "My_pressure_Nm", "My_viscous_Nm"]
    df_t = pd.DataFrame(rows, columns=cols)
    df_t.to_csv(OUT_CSV, index=False)

    qS = 0.5 * 1.225 * 20.0 ** 2 * (math.pi * 1.0 ** 2 / 4.0)
    a = df_t.to_numpy()
    late1 = df_t[df_t["Time_s"] >= 1.0]
    late15 = df_t[df_t["Time_s"] >= 1.5]
    ipk = int(df_t["Fz_N"].idxmax())
    imy = int(df_t["My_Nm"].abs().idxmax())
    ify = int(df_t["Fy_N"].abs().idxmax())
    fin = df_t.iloc[-1]

    # Steady comparison
    df_aero = pd.read_csv(ROOT / "data" / "aero_database.csv")
    s90 = df_aero[df_aero["Alpha_deg"] == 90.0].iloc[0]

    # Check if AI disclosure is in Rocket Landing Research_Paper.docx
    doc = Document(ROOT / "documents" / "Rocket Landing Research_Paper.docx")
    full_txt = "\n".join(p.text for p in doc.paragraphs)
    has_ai = ("Generative AI" in full_txt) or ("Antigravity" in full_txt)

    # Check checkMesh stats for transient mesh
    summary = {
        "case_folder": "Openfoam sim results",
        "solver": "foamRun (incompressibleFluid, transient PIMPLE, backward time scheme)",
        "turbulence_model": "kOmegaSST (URANS, full 3-D, no symmetry plane)",
        "mesh_cells": 97312,
        "max_skewness": 1.12055,
        "max_non_ortho_deg": 56.9737,
        "avg_non_ortho_deg": 7.90306,
        "max_aspect_ratio": 4.63415,
        "u_inf_m_s": 20.0,
        "alpha_deg": 90.0,
        "Re_D": 20.0 * 1.0 / 1.5e-5,
        "t_start_s": float(df_t["Time_s"].iloc[0]),
        "t_end_s": float(df_t["Time_s"].iloc[-1]),
        "n_saved_field_frames": 100,
        "write_interval_s": 0.02,
        "n_force_samples": int(len(df_t)),
        "startup_peak_Fz_N": float(df_t.loc[ipk, "Fz_N"]),
        "startup_peak_Fz_t_s": float(df_t.loc[ipk, "Time_s"]),
        "startup_peak_CD": float(df_t.loc[ipk, "Fz_N"] / qS),
        "peak_abs_Fy_N": float(abs(df_t.loc[ify, "Fy_N"])),
        "peak_Fy_signed_N": float(df_t.loc[ify, "Fy_N"]),
        "peak_Fy_t_s": float(df_t.loc[ify, "Time_s"]),
        "Fy_min_N": float(df_t["Fy_N"].min()),
        "Fy_max_N": float(df_t["Fy_N"].max()),
        "peak_abs_My_Nm": float(abs(df_t.loc[imy, "My_Nm"])),
        "peak_My_signed_Nm": float(df_t.loc[imy, "My_Nm"]),
        "peak_My_t_s": float(df_t.loc[imy, "Time_s"]),
        "late_1s_Fy_min_N": float(late1["Fy_N"].min()),
        "late_1s_Fy_max_N": float(late1["Fy_N"].max()),
        "late_1s_Fy_std_N": float(late1["Fy_N"].std()),
        "late_1s_Fz_mean_N": float(late1["Fz_N"].mean()),
        "late_1s_Fz_std_N": float(late1["Fz_N"].std()),
        "late_1s_My_mean_Nm": float(late1["My_Nm"].mean()),
        "late_1s_My_std_Nm": float(late1["My_Nm"].std()),
        "late_15s_Fx_mean_N": float(late15["Fx_N"].mean()),
        "late_15s_Fz_mean_N": float(late15["Fz_N"].mean()),
        "late_15s_My_mean_Nm": float(late15["My_Nm"].mean()),
        "final_Fx_N": float(fin["Fx_N"]),
        "final_Fy_N": float(fin["Fy_N"]),
        "final_Fz_N": float(fin["Fz_N"]),
        "final_Fz_pressure_N": float(fin["Fz_pressure_N"]),
        "final_Fz_viscous_N": float(fin["Fz_viscous_N"]),
        "final_My_Nm": float(fin["My_Nm"]),
        "final_CA": float(fin["Fx_N"] / qS),
        "final_CN_CD": float(fin["Fz_N"] / qS),
        "final_Cm_OF": float(fin["My_Nm"] / qS),
        "final_x_cp_m": float(2.55 - fin["My_Nm"] / fin["Fz_N"]),
        "steady_half_a90_Fx_N": float(s90["Fx_full_N"]),
        "steady_half_a90_Fz_N": float(s90["Fz_full_N"]),
        "steady_half_a90_My_Nm": float(s90["My_full_Nm"]),
        "steady_half_a90_CA": float(s90["CA"]),
        "steady_half_a90_CN_CD": float(s90["CD"]),
        "steady_half_a90_Cm_OF": float(s90["Cm_OF"]),
        "steady_half_a90_x_cp_m": float(s90["x_cp_m"]),
        "diff_Fz_transient_vs_steady_pct": float(100.0 * (fin["Fz_N"] - s90["Fz_full_N"]) / s90["Fz_full_N"]),
        "diff_My_transient_vs_steady_pct": float(100.0 * (fin["My_Nm"] - s90["My_full_Nm"]) / s90["My_full_Nm"]),
        "diff_xcp_transient_vs_steady_m": float((2.55 - fin["My_Nm"] / fin["Fz_N"]) - s90["x_cp_m"]),
        "existing_docx_has_ai_disclosure": has_ai,
    }
    OUT_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
