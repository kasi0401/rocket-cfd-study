# CFD-Informed Planar Reusable-Rocket Landing: Cascade PID vs. Hover-Linearized LQR

**Author:** Sushanth Kasisomayajula  
Department of Aerospace Engineering, SRM Institute of Science and Technology, Kattankulathur, India

> **Status:** Working manuscript (Version 2.1, December 2026) — OpenFOAM 14 steady + full 3-D transient study coupled to a paired Monte Carlo flight-control comparison.

![Full 3-D Transient OpenFOAM 14 Crosswind Wake](figures/vortex_shedding_hero_frame.png)

## Research Question

> How do aerodynamic forces and pitching moments (computed in OpenFOAM 14) influence the landing performance of cascade PID and hover-linearized discrete-time LQR controllers in a planar reusable-rocket descent model, and how does incorporating aerodynamic effects change their relative performance?

## Key Findings

1. **Tail-first pitch instability (`α = 2°–85°`):** OpenFOAM 14 (`kOmegaSST` RANS, watertight `6.00 m × 1.00 m` VTVL STL) predicts a strong overturning pitching moment peaking at `Cm = +2.196` at `α = 45°`, crossing zero near `α = 85°` (`xCP = 2.529 m` vs. `xCG = 2.550 m`).
2. **Full 3-D transient crosswind verification (`α = 90°`):** Removing the `y = 0` mirror wall (`97,312` full 3-D cells, `PIMPLE`, `100` saved frames over `t = 0.00–2.00 s`) eliminates the steady-state axial jump (`CA: +0.399 → −0.044`), places `xCP` at `2.913 m` (within `3.8 cm` of the rocket's geometric centroid `2.951 m`), and yields `+33.8%` higher crosswind drag (`892.9 N`, startup peak `1,378.6 N` at `t = 0.08 s`).
3. **Controller accuracy reversal under real wind:**

| Condition (`n = 300` matched pairs) | PID Success | PID Mean Err | LQR Success | LQR Mean Err |
|---|---:|---:|---:|---:|
| Calm air, No Aero | 300/300 | 0.400 m | 300/300 | **0.095 m** |
| Calm air, CFD Aero | 300/300 | 0.392 m | 300/300 | **0.130 m** |
| Wind (`w₀~N(0,6 m/s)`), No Aero | 300/300 | 0.431 m | 300/300 | **0.101 m** |
| **Wind (`w₀~N(0,6 m/s)`), CFD Aero** | **299/300 (99.7%)** | **0.721 m** | **271/300 (90.3%)** | **2.117 m** |

4. **Root mechanism:** Neither controller has lateral integral action, and the implemented PID has **`4.12×` higher `x → gimbal` gain** (`0.0300` vs. `0.00729 rad/m`) and **`3.72×` higher `vx → gimbal` damping** (`0.2500` vs. `0.06714 rad/(m/s)`) than the hover-linearized LQR. Even at `1.5×` aerodynamic loads (bracketing the `+33.8%` 3-D transient drag increase), PID scores `100/100` vs. LQR's `82/100`.

![Full 3-D Transient vs Steady Crosswind Verification](figures/fig6_transient_crosswind.png)

## Repository Structure

```text
rocket_cfd_study/
├── documents/                 # Final Word (.docx) & PDF papers (journal + 8th-grader edition)
├── figures/                   # All publication figures (fig1–fig6 PNG/PDF/HTML), dashboard & HD MP4
├── data/                      # Verified CSV/JSON tables (aero database, GCI, paired stats, transient)
├── geometry/                  # Watertight rocket STLs (+X OpenFOAM & +Z CAD), spec JSON & 3-D preview
├── openfoam_case_reference/   # Standalone OpenFOAM 14 steady template case
├── Openfoam sim results/      # Full 3-D transient case setup, postProcessing/, rocket.foam & HD MP4*
├── cfd_raw/                   # Raw OpenFOAM force logs & cutPlane slices (21 steady runs)
├── generate_rocket_stl.py     # Builds and verifies watertight VTVL rocket STL
├── build_openfoam_case.py     # Parameterized OpenFOAM 14 steady case generator
├── generate_sweep_cases.py    # Generates 16-case alpha/Re sweep
├── run_mesh_study.sh          # Runs Coarse / Medium / Fine mesh study in WSL2 OpenFOAM 14
├── run_sweep.sh / run_fillin.sh
├── parse_cfd_database.py      # Parses forces, Roache GCI, symmetry & Re checks
├── build_transient_case.py    # Builds full 3-D transient PIMPLE case (alpha = 90 deg)
├── run_transient.sh           # Runs transient simulation in WSL2 OpenFOAM 14
├── extract_transient_stats.py # Extracts transient stats & compares vs. steady 90 deg
├── rocket_cfd_coupled.py      # Paired PID vs. LQR Monte Carlo simulator + unit tests
├── generate_figures.py        # Builds fig1–fig5 (Plotly HTML + Matplotlib PDF/PNG)
├── update_figures_with_transient.py  # Adds transient gold-star check, fig6 & dashboard tab
├── render_vortex_video.py     # Encodes 1920x1080 H.264 wake video
└── Updated_Manuscript_CFD_PID_LQR.md
```

*\*Note: The 99 binary ParaView time directories (`0.02`–`2`, ~1.4 GB) inside `Openfoam sim results/` are excluded via `.gitignore` to stay well under GitHub's repository size limit. All setup files (`0/`, `constant/`, `system/`), `postProcessing/` outputs, `rocket.foam`, and the rendered HD video are included so anyone can re-run `run_transient.sh` to regenerate the full 3-D frames.*

## How to Reproduce

1. **Install Python dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
2. **Generate rocket STL geometry:**
   ```bash
   python generate_rocket_stl.py
   ```
3. **Run OpenFOAM 14 CFD (Linux / WSL2 Ubuntu with `/opt/openfoam14`):**
   ```bash
   bash run_mesh_study.sh
   python generate_sweep_cases.py && bash run_sweep.sh && bash run_fillin.sh
   python parse_cfd_database.py
   python build_transient_case.py && bash run_transient.sh
   python extract_transient_stats.py
   ```
4. **Run coupled PID vs. LQR simulations & build figures:**
   ```bash
   python rocket_cfd_coupled.py
   python generate_figures.py
   python update_figures_with_transient.py
   python render_vortex_video.py
   ```
5. **Explore interactively:** Open `figures/cfd_rocket_dashboard.html` in any web browser.

## Limitations

Steady-RANS plume-off baseline (`y+ = 364–469`), generic finless demonstrator geometry (no grid fins or landing legs), 2-D planar flight dynamics, constant `Isp = 300 s`, ideal sensors/actuators, URANS damping in the `α = 90°` transient run, and fixed baseline controller tunings.

## Generative AI Disclosure

During the preparation of this repository and accompanying manuscripts, Google Antigravity (powered by Gemini) assisted with scripting, OpenFOAM 14 case setup, data parsing, plotting, video rendering, prose clarity edits, and document formatting. All CFD and flight-control simulations were executed directly in OpenFOAM 14 and Python on the author's local workstation. The author reviewed and takes full responsibility for all code, data, figures, references, and conclusions.

## Citation

```bibtex
@misc{kasisomayajula2026rocketcfd,
  author       = {Kasisomayajula, Sushanth},
  title        = {How Airflow Changes Rocket Landing Control: A Paired Comparison of Cascade PID and Hover-Linearized LQR Using OpenFOAM CFD},
  year         = {2026},
  note         = {Working Manuscript v2.1, SRM Institute of Science and Technology}
}
```
