#!/usr/bin/env python3
"""Generate the full 17-case OpenFOAM 14 aerodynamic sweep (reusing medium mesh)."""
from __future__ import annotations

import shutil
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_openfoam_case import generate_case

ROOT = Path(__file__).resolve().parent
STL = ROOT / "geometry" / "rocket_vtvl_body.stl"
RUNS = ROOT / "openfoam_runs" / "sweep"

CASES = [
    # (name, U_m_s, alpha_deg, end_time, include_cutplane)
    ("a00_u20",  20.0,  0.0, 500, True),
    ("a02_u20",  20.0,  2.0, 500, False),
    ("a04_u20",  20.0,  4.0, 500, False),
    # a06_u20 already solved in mesh_study/medium!
    ("a08_u20",  20.0,  8.0, 500, False),
    ("a10_u20",  20.0, 10.0, 500, False),
    ("a12_u20",  20.0, 12.0, 550, True),
    ("am06_u20", 20.0, -6.0, 500, False),  # anti-symmetry verification
    ("a20_u20",  20.0, 20.0, 600, False),
    ("a30_u20",  20.0, 30.0, 600, True),
    ("a45_u20",  20.0, 45.0, 650, False),
    ("a60_u20",  20.0, 60.0, 650, True),
    ("a75_u20",  20.0, 75.0, 650, False),
    ("a90_u20",  20.0, 90.0, 650, True),
    # Reynolds-number / velocity sensitivity at alpha = 6 deg
    ("a06_u05",   5.0,  6.0, 500, False),
    ("a06_u10",  10.0,  6.0, 500, False),
    ("a06_u30",  30.0,  6.0, 500, False),
]


def main() -> None:
    if RUNS.exists():
        shutil.rmtree(RUNS)
    RUNS.mkdir(parents=True, exist_ok=True)
    for name, u_mag, alpha_deg, end_time, cutplane in CASES:
        generate_case(
            case_dir=RUNS / name,
            stl_path=STL,
            mesh_level="medium",
            u_mag=u_mag,
            alpha_deg=alpha_deg,
            rho=1.225,
            nu=1.50e-5,
            end_time=end_time,
            write_interval=end_time,  # only write final field for speed & disk
            n_procs=8,
            include_cutplane=cutplane,
            with_mesh_only=True,
        )
    print(f"Generated {len(CASES)} sweep cases in {RUNS}")


if __name__ == "__main__":
    main()
