#!/usr/bin/env python3
"""Parse all OpenFOAM 14 CFD results into a verified aerodynamic database."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parent
RAW_MESH = ROOT / "cfd_raw" / "mesh_study"
RAW_SWEEP = ROOT / "cfd_raw" / "sweep"
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

RHO = 1.225
NU = 1.50e-5
D_REF = 1.0
L_REF = 1.0
S_REF_FULL = math.pi * (D_REF ** 2) / 4.0
S_REF_HALF = 0.5 * S_REF_FULL
CG_X = 2.55
BODY_L = 6.00

CASE_META = [
    ("a00_u20",  20.0,  0.0, "alpha_sweep"),
    ("a02_u20",  20.0,  2.0, "alpha_sweep"),
    ("a04_u20",  20.0,  4.0, "alpha_sweep"),
    ("a06_u20",  20.0,  6.0, "alpha_sweep"),
    ("a08_u20",  20.0,  8.0, "alpha_sweep"),
    ("a10_u20",  20.0, 10.0, "alpha_sweep"),
    ("a12_u20",  20.0, 12.0, "alpha_sweep"),
    ("am06_u20", 20.0, -6.0, "symmetry_check"),
    ("a20_u20",  20.0, 20.0, "alpha_sweep"),
    ("a30_u20",  20.0, 30.0, "alpha_sweep"),
    ("a45_u20",  20.0, 45.0, "alpha_sweep"),
    ("a60_u20",  20.0, 60.0, "alpha_sweep"),
    ("a75_u20",  20.0, 75.0, "alpha_sweep"),
    ("a80_u20",  20.0, 80.0, "alpha_sweep"),
    ("a85_u20",  20.0, 85.0, "alpha_sweep"),
    ("a90_u20",  20.0, 90.0, "alpha_sweep"),
    ("a06_u05",   5.0,  6.0, "re_sweep"),
    ("a06_u10",  10.0,  6.0, "re_sweep"),
    ("a06_u30",  30.0,  6.0, "re_sweep"),
]

NUM_RE = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


def parse_forces_file(path: Path, avg_window: int = 120) -> Tuple[np.ndarray, np.ndarray, int]:
    """Return (mean_row, std_row, total_iters) from OpenFOAM forces.dat.

    Columns in returned array:
      [t, Fx_p, Fy_p, Fz_p, Fx_v, Fy_v, Fz_v, Mx_p, My_p, Mz_p, Mx_v, My_v, Mz_v]
    All values are raw half-domain values from OpenFOAM.
    """
    rows = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        nums = [float(x) for x in NUM_RE.findall(s)]
        if len(nums) >= 13:
            rows.append(nums[:13])
    arr = np.asarray(rows, dtype=float)
    w = min(avg_window, len(arr))
    return arr[-w:].mean(axis=0), arr[-w:].std(axis=0), len(arr)


def parse_force_coeffs(path: Path, avg_window: int = 120) -> Tuple[float, float, float, float, float]:
    """Return (Cm_mean, Cd_mean, Cl_mean, Cd_std, Cm_std) from forceCoeffs.dat."""
    data = np.loadtxt(path)
    w = min(avg_window, len(data))
    tail = data[-w:]
    return (
        float(tail[:, 1].mean()),
        float(tail[:, 2].mean()),
        float(tail[:, 3].mean()),
        float(tail[:, 2].std()),
        float(tail[:, 1].std()),
    )


def parse_log_diagnostics(log_path: Path) -> Dict[str, float]:
    txt = log_path.read_text(encoding="utf-8", errors="ignore")
    out: Dict[str, float] = {}
    yp = re.findall(
        r"rocket.*?min\s*=\s*([\d.eE+-]+).*?max\s*=\s*([\d.eE+-]+).*?average\s*=\s*([\d.eE+-]+)",
        txt,
    )
    if yp:
        out["yPlus_min"] = float(yp[-1][0])
        out["yPlus_max"] = float(yp[-1][1])
        out["yPlus_avg"] = float(yp[-1][2])
    else:
        out["yPlus_min"] = out["yPlus_max"] = out["yPlus_avg"] = float("nan")
    p_res = re.findall(r"Solving for p, Initial residual = ([\d.eE+-]+), Final residual = ([\d.eE+-]+)", txt)
    if p_res:
        out["p_init_res_final"] = float(p_res[-1][0])
        out["p_final_res_final"] = float(p_res[-1][1])
    else:
        out["p_init_res_final"] = out["p_final_res_final"] = float("nan")
    t_clk = re.findall(r"ExecutionTime = ([\d.eE+-]+) s", txt)
    out["solve_time_s"] = float(t_clk[-1]) if t_clk else float("nan")
    return out


def parse_one_case(case_dir: Path, name: str, u_mag: float, alpha_deg: float, group: str) -> dict:
    f_mean, f_std, n_iter = parse_forces_file(case_dir / "postProcessing" / "forcesBody" / "0" / "forces.dat")
    cm_w, cd_w, cl_w, cd_std, cm_w_std = parse_force_coeffs(
        case_dir / "postProcessing" / "forceCoeffsWind" / "0" / "forceCoeffs.dat"
    )
    diag = parse_log_diagnostics(case_dir / "log.foamRun")

    # Full-body forces/moments (2x half-domain symmetry)
    fx_p, fx_v = 2.0 * f_mean[1], 2.0 * f_mean[4]
    fz_p, fz_v = 2.0 * f_mean[3], 2.0 * f_mean[6]
    my_p, my_v = 2.0 * f_mean[8], 2.0 * f_mean[11]
    fx_tot, fz_tot, my_tot = fx_p + fx_v, fz_p + fz_v, my_p + my_v

    fx_std = 2.0 * math.hypot(f_std[1], f_std[4])
    fz_std = 2.0 * math.hypot(f_std[3], f_std[6])
    my_std = 2.0 * math.hypot(f_std[8], f_std[11])

    q = 0.5 * RHO * u_mag * u_mag
    qS = q * S_REF_FULL
    qSL = qS * L_REF

    CA = fx_tot / qS
    CN = fz_tot / qS
    Cm_OF = my_tot / qSL
    CA_pressure = fx_p / qS
    CA_viscous = fx_v / qS
    CN_pressure = fz_p / qS
    CN_viscous = fz_v / qS

    # Cross-check wind-frame drag & lift from body-frame forces
    a_rad = math.radians(alpha_deg)
    CD_check = CA * math.cos(a_rad) + CN * math.sin(a_rad)
    CL_check = -CA * math.sin(a_rad) + CN * math.cos(a_rad)

    # Center of pressure along X axis (tail=0, nose=6.0 m):
    # OpenFOAM: My = - (x_cp - x_cg) * Fz  =>  x_cp = x_cg - My / Fz
    if abs(CN) >= 0.05:
        x_cp_m = CG_X - my_tot / fz_tot
        x_cp_over_L = x_cp_m / BODY_L
    else:
        x_cp_m = float("nan")
        x_cp_over_L = float("nan")

    Re_D = u_mag * D_REF / NU
    Re_L = u_mag * BODY_L / NU

    return {
        "Case": name,
        "Group": group,
        "U_m_s": u_mag,
        "Alpha_deg": alpha_deg,
        "Re_D": Re_D,
        "Re_L": Re_L,
        "Iterations": n_iter,
        "q_Pa": q,
        "Fx_full_N": fx_tot,
        "Fz_full_N": fz_tot,
        "My_full_Nm": my_tot,
        "CA": CA,
        "CN": CN,
        "Cm_OF": Cm_OF,
        "CA_pressure": CA_pressure,
        "CA_viscous": CA_viscous,
        "CN_pressure": CN_pressure,
        "CN_viscous": CN_viscous,
        "CD": cd_w,
        "CL": cl_w,
        "Cm_wind": cm_w,
        "CD_body_check": CD_check,
        "CL_body_check": CL_check,
        "CA_std": fx_std / qS,
        "CN_std": fz_std / qS,
        "Cm_std": my_std / qSL,
        "CD_std": cd_std,
        "x_cp_m": x_cp_m,
        "x_cp_over_L": x_cp_over_L,
        "viscous_drag_share_pct": 100.0 * fx_v / fx_tot if abs(fx_tot) > 1e-9 else float("nan"),
        **diag,
    }


def roache_gci(f1: float, f2: float, f3: float, n1: int, n2: int, n3: int, fs: float = 1.25) -> dict:
    """Compute Celik/Roache Grid Convergence Index (1=fine, 2=medium, 3=coarse)."""
    r21 = (n1 / n2) ** (1.0 / 3.0)
    r32 = (n2 / n3) ** (1.0 / 3.0)
    eps32 = f3 - f2
    eps21 = f2 - f1
    if abs(eps21) < 1e-12 or abs(eps32) < 1e-12 or (eps32 / eps21) <= 0:
        # Oscillatory convergence -> report simple relative difference
        return {
            "mode": "oscillatory_or_non_monotonic",
            "r21": r21,
            "r32": r32,
            "p_order": float("nan"),
            "f_ext21": float("nan"),
            "e_a21_pct": 100.0 * abs(eps21 / f1) if abs(f1) > 1e-12 else float("nan"),
            "GCI_fine_pct": float("nan"),
            "GCI_medium_pct": float("nan"),
        }
    # Fixed-point solve for apparent order p (Celik et al., 2008)
    s = 1.0 if (eps32 / eps21) > 0 else -1.0
    p = max(0.5, min(6.0, abs(math.log(abs(eps32 / eps21))) / math.log(r21)))
    for _ in range(50):
        q_p = math.log((r21 ** p - s) / (r32 ** p - s))
        p_new = abs(math.log(abs(eps32 / eps21)) + q_p) / math.log(r21)
        p_new = max(0.1, min(6.0, p_new))
        if abs(p_new - p) < 1e-7:
            p = p_new
            break
        p = p_new
    f_ext21 = (r21 ** p * f1 - f2) / (r21 ** p - 1.0)
    e_a21 = abs((f1 - f2) / f1)
    e_a32 = abs((f2 - f3) / f2)
    gci_fine = fs * e_a21 / (r21 ** p - 1.0)
    gci_med = fs * e_a32 / (r32 ** p - 1.0)
    return {
        "mode": "monotonic",
        "r21": r21,
        "r32": r32,
        "p_order": p,
        "f_ext21": f_ext21,
        "e_a21_pct": 100.0 * e_a21,
        "e_a32_pct": 100.0 * e_a32,
        "GCI_fine_pct": 100.0 * gci_fine,
        "GCI_medium_pct": 100.0 * gci_med,
    }


def main() -> None:
    # 1. Mesh independence study
    mesh_rows = []
    mesh_cells = {"coarse": 21681, "medium": 52615, "fine": 596761}
    for m in ("coarse", "medium", "fine"):
        cdir = RAW_MESH / m
        row = parse_one_case(cdir, f"mesh_{m}", 20.0, 6.0, "mesh_study")
        row["Mesh"] = m
        row["Cells"] = mesh_cells[m]
        cm_txt = (cdir / "log.checkMesh").read_text(encoding="utf-8", errors="ignore")
        mo = re.findall(r"non-orthogonality Max:\s*([\d.]+)\s+average:\s*([\d.]+)", cm_txt)
        sk = re.findall(r"Max skewness\s*=\s*([\d.]+)", cm_txt)
        ar = re.findall(r"Max aspect ratio\s*=\s*([\d.]+)", cm_txt)
        row["MaxNonOrtho_deg"] = float(mo[0][0]) if mo else float("nan")
        row["AvgNonOrtho_deg"] = float(mo[0][1]) if mo else float("nan")
        row["MaxSkewness"] = float(sk[0]) if sk else float("nan")
        row["MaxAspectRatio"] = float(ar[0]) if ar else float("nan")
        mesh_rows.append(row)

    df_mesh = pd.DataFrame(mesh_rows)
    df_mesh["CD_diff_vs_fine_pct"] = 100.0 * (df_mesh["CD"] - df_mesh.loc[2, "CD"]) / df_mesh.loc[2, "CD"]
    df_mesh["Cm_diff_vs_fine_pct"] = 100.0 * (df_mesh["Cm_OF"] - df_mesh.loc[2, "Cm_OF"]) / df_mesh.loc[2, "Cm_OF"]
    df_mesh.to_csv(DATA_DIR / "mesh_independence_summary.csv", index=False)

    gci_cd = roache_gci(
        df_mesh.loc[2, "CD"], df_mesh.loc[1, "CD"], df_mesh.loc[0, "CD"],
        mesh_cells["fine"], mesh_cells["medium"], mesh_cells["coarse"],
    )
    gci_cm = roache_gci(
        df_mesh.loc[2, "Cm_OF"], df_mesh.loc[1, "Cm_OF"], df_mesh.loc[0, "Cm_OF"],
        mesh_cells["fine"], mesh_cells["medium"], mesh_cells["coarse"],
    )
    (DATA_DIR / "mesh_independence_gci.json").write_text(
        json.dumps({"CD": gci_cd, "Cm_OF": gci_cm, "note": "Celik/Roache GCI at alpha=6 deg, U=20 m/s"}, indent=2),
        encoding="utf-8",
    )

    # 2. Full sweep database
    sweep_rows = []
    for name, u_mag, alpha_deg, grp in CASE_META:
        cdir = RAW_SWEEP / name
        if not cdir.exists():
            print(f"WARNING: Missing sweep case {name}")
            continue
        sweep_rows.append(parse_one_case(cdir, name, u_mag, alpha_deg, grp))
    df_all = pd.DataFrame(sweep_rows)
    df_all.to_csv(DATA_DIR / "aero_all_cases.csv", index=False)

    df_alpha = df_all[df_all["Group"] == "alpha_sweep"].sort_values("Alpha_deg").reset_index(drop=True)
    df_alpha.to_csv(DATA_DIR / "aero_database.csv", index=False)

    # Reynolds-number check (include U=20 from alpha_sweep at alpha=6)
    df_re = df_all[(df_all["Alpha_deg"] == 6.0) & (df_all["Group"].isin(["re_sweep", "alpha_sweep"]))].sort_values("U_m_s").reset_index(drop=True)
    df_re.to_csv(DATA_DIR / "aero_reynolds_check.csv", index=False)

    # Symmetry & anti-symmetry check (+6 vs -6)
    sym_rows = df_all[df_all["Alpha_deg"].isin([-6.0, 0.0, 6.0])].sort_values("Alpha_deg").reset_index(drop=True)
    sym_rows.to_csv(DATA_DIR / "aero_symmetry_check.csv", index=False)

    # Consistency summary
    max_cd_diff = float(np.max(np.abs(df_all["CD"] - df_all["CD_body_check"])))
    max_cl_diff = float(np.max(np.abs(df_all["CL"] - df_all["CL_body_check"])))
    summary = {
        "n_mesh_study_cases": len(df_mesh),
        "n_sweep_cases": len(df_all),
        "alpha_range_deg": [float(df_alpha["Alpha_deg"].min()), float(df_alpha["Alpha_deg"].max())],
        "max_body_vs_wind_CD_residual": max_cd_diff,
        "max_body_vs_wind_CL_residual": max_cl_diff,
        "gci_CD": gci_cd,
        "gci_Cm": gci_cm,
        "alpha0_CN": float(df_alpha.loc[df_alpha["Alpha_deg"] == 0.0, "CN"].iloc[0]) if (df_alpha["Alpha_deg"] == 0.0).any() else None,
        "alpha0_Cm": float(df_alpha.loc[df_alpha["Alpha_deg"] == 0.0, "Cm_OF"].iloc[0]) if (df_alpha["Alpha_deg"] == 0.0).any() else None,
    }
    (DATA_DIR / "cfd_validation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n=== MESH INDEPENDENCE STUDY (U = 20 m/s, alpha = 6 deg) ===")
    print(df_mesh[["Mesh", "Cells", "CD", "CA", "CN", "Cm_OF", "yPlus_avg", "CD_diff_vs_fine_pct", "Cm_diff_vs_fine_pct"]].to_string(index=False))
    print("\nGCI CD:", json.dumps(gci_cd))
    print("GCI Cm:", json.dumps(gci_cm))

    print("\n=== AERODYNAMIC DATABASE (U = 20 m/s, Re_D = 1.33e6) ===")
    print(df_alpha[["Alpha_deg", "CA", "CN", "Cm_OF", "CD", "CL", "x_cp_m", "viscous_drag_share_pct", "CD_std", "yPlus_avg"]].to_string(index=False))

    print("\n=== REYNOLDS-NUMBER CHECK (alpha = 6 deg) ===")
    print(df_re[["U_m_s", "Re_D", "CA", "CN", "Cm_OF", "CD", "viscous_drag_share_pct"]].to_string(index=False))

    print("\n=== SYMMETRY / ANTI-SYMMETRY CHECK ===")
    print(sym_rows[["Alpha_deg", "CA", "CN", "Cm_OF", "CD", "CL"]].to_string(index=False))
    print(f"\nMax body-vs-wind forceCoeffs consistency residual: dCD={max_cd_diff:.3e}, dCL={max_cl_diff:.3e}")


if __name__ == "__main__":
    main()
