# CFD-Informed Paired Evaluation of Cascade PID and Hover-Linearized LQR for Planar Reusable-Rocket Descent

**Sushanth Kasisomayajula**  
Department of Aerospace Engineering, SRM Institute of Science and Technology, Kattankulathur, India  
*Corresponding author: [insert institutional email]*  
*Manuscript type: Full-length research article | Research status: CFD-informed simulation study*

---

## Abstract

This study extends a paired planar powered-descent comparison of cascade proportional-integral-derivative (PID) control and hover-linearized discrete-time linear-quadratic regulation (LQR) by coupling a steady three-dimensional Reynolds-averaged Navier–Stokes (RANS) aerodynamic database computed in OpenFOAM 14 ($k\text{-}\omega$ SST turbulence model) to a nonlinear variable-mass descent simulator. A representative axisymmetric, finless, plume-off reusable vertical-takeoff-and-landing (VTVL) demonstrator geometry ($L = 6.00\text{ m}$, $D = 1.00\text{ m}$, $S_{\rm ref} = 0.7854\text{ m}^2$, $\ell_g = 2.00\text{ m}$, $m_0 = 2000\text{ kg}$, $I_{yy,0} = 2500\text{ kg}\cdot\text{m}^2$) is modeled as a watertight triangulated surface (27,456 triangles) and evaluated across tail-first angles of attack $\alpha = 0^\circ\text{–}90^\circ$ (plus a $-6^\circ$ anti-symmetry check, a $Re_D = 3.33\times 10^5\text{–}2.00\times 10^6$ velocity check, and a three-level mesh independence study). OpenFOAM reveals a strong destabilizing tail-first pitching moment ($C_m$ rising to $+2.196$ at $\alpha = 45^\circ$, with $x_{\rm CP} < x_{\rm CG}$ for $\alpha < 85^\circ$) before crossing zero near $\alpha = 85^\circ$ ($x_{\rm CP} = 2.529\text{ m}$ vs. $x_{\rm CG} = 2.550\text{ m}$) toward the area centroid in pure crossflow ($\alpha = 90^\circ$: $C_N = 3.467$, $C_m = -2.030$).

Coupling the aerodynamic database to a physical atmospheric wind-velocity model ($\vec{V}_{\rm rel} = \vec{V}_{\rm rocket} - \vec{V}_{\rm air}$) in a matched $2\times 2$ factorial design ($n = 300$ paired trials per condition) **reverses the relative landing-accuracy ranking** of the two implemented controllers. Without aerodynamic forces or in calm air ($V_{\rm wind} = 0$), LQR achieves lower mean landing error than PID ($0.095\text{–}0.130\text{ m}$ vs. $0.392\text{–}0.400\text{ m}$; both $300/300$ successful). Under physical crosswind ($w_0 \sim \mathcal{N}(0, 6\text{ m/s})$, Ornstein–Uhlenbeck gusts $\sigma_g = 2.5\text{ m/s}$), PID achieves $299/300$ ($99.67\%$) successes with $0.721\text{ m}$ mean landing error, whereas LQR drops to $271/300$ ($90.33\%$) with $2.117\text{ m}$ mean error (paired difference LQR minus PID: $-9.33\text{ pp}$, 95% bootstrap CI $[-12.67, -6.33]\text{ pp}$; error difference $+1.395\text{ m}$, 95% CI $[+1.188, +1.619]\text{ m}$). All 30 failures occurred solely via the $|x_{\rm touch}| \le 5\text{ m}$ position threshold. A higher-power crosswind sweep ($n = 100$ pairs/level, $V_w = 0\text{–}18\text{ m/s}$) identifies a controller crossover between $0$ and $3\text{ m/s}$ and a sharp LQR success-rate decline from $92\%$ ($9\text{ m/s}$) to $12\%$ ($12\text{ m/s}$), $1\%$ ($15\text{ m/s}$), and $0\%$ ($18\text{ m/s}$). Gain inspection explains the divergence directly: the implemented cascade PID carries $4.12\times$ higher effective horizontal-position stiffness and $3.72\times$ higher lateral-velocity damping than the hover-linearized LQR, while neither controller includes lateral integral action. These findings remain model-conditional and describe the specified steady-RANS plume-off aerodynamic model and implemented controller tunings rather than flight-vehicle performance.

**Keywords:** reusable launch vehicle; powered descent; OpenFOAM; $k\text{-}\omega$ SST; tail-first aerodynamics; thrust-vector control; cascade PID; discrete-time LQR; paired Monte Carlo simulation

---

## 1. Introduction and Research Question

The original baseline study evaluated cascade PID and hover-linearized discrete-time LQR controllers on a six-state planar variable-mass powered-descent model driven by a prescribed Ornstein–Uhlenbeck (OU) horizontal acceleration disturbance $a_d(t)$, with no aerodynamic forces, no aerodynamic moments, and no physical atmospheric velocity field. While that baseline provided an internally verified benchmark ($300/300$ PID vs. $299/300$ LQR successes), omitting surrounding airflow left open a central engineering question for reusable-booster descent: *do aerodynamic forces and pitching moments materially alter controller performance and relative ranking?*

### Upgraded Research Question

> How do aerodynamic forces and moments influence the landing performance of cascade PID and hover-linearized LQR controllers in a planar reusable-rocket descent model, and how does incorporating aerodynamic effects change their relative performance?

To answer this question without conflating abstract acceleration disturbances with physical airflow, this work:
1. Constructs and verifies a watertight, parametric STL geometry representative of a finless VTVL demonstrator sized consistently with the baseline mass/inertia parameters;
2. Computes a 3-D steady RANS ($k\text{-}\omega$ SST) aerodynamic database in **OpenFOAM 14 (OpenFOAM Foundation)** across the tail-first descent envelope ($\alpha = 0^\circ\text{–}90^\circ$), accompanied by a three-level mesh-independence study, Grid Convergence Index (GCI), anti-symmetry check, and Reynolds-number check;
3. Couples $(C_A, C_N, C_m)$ into the planar dynamics using exact relative-airflow kinematics ($\vec{V}_{\rm rel} = \vec{V}_{\rm rocket} - \vec{V}_{\rm air}$) and an ISA troposphere density profile $\rho(z)$;
4. Executes a matched $2\times 2$ factorial comparison (Case A: no aero; Case B: CFD-informed aero) alongside baseline reproduction, an $n = 100$ pairs/level crosswind-speed sweep, and an aerodynamic-scale/CG-offset uncertainty study.

---

## 2. Representative Vehicle Geometry

Because the baseline paper defines a generic planar rigid body ($m_0 = 2000\text{ kg}$, dry mass $1200\text{ kg}$, $I_{yy,0} = 2500\text{ kg}\cdot\text{m}^2$, gimbal arm $\ell_g = 2.00\text{ m}$), **no aerodynamic coefficients are attributed to any proprietary launch vehicle**. Instead, a generic axisymmetric, finless, plume-off VTVL demonstrator geometry was defined parametrically (`generate_rocket_stl.py`) to match the baseline's gimbal arm and inertia scale:

| Parameter / Section | Value / Axial Station $x$ (m) | Notes |
|---|---|---|
| Total length $L$ | `6.00 m` | $L/D = 6.0$ |
| Fuselage diameter $D$ | `1.00 m` | Reference length $L_{\rm ref} = 1.00\text{ m}$ |
| Reference area $S_{\rm ref}$ | `0.7854 m²` | $\pi D^2 / 4$ |
| Nozzle exit cap (closed, plume-off) | `0.00–0.02 m` | Rounded lip ($r = 0.29\text{ m}$) |
| External bell nozzle contour | `0.02–0.42 m` | Parabolic taper to $r = 0.17\text{ m}$ throat collar |
| Aft engine bay collar | `0.42–0.55 m` | Smooth cosine transition to $r = 0.38\text{ m}$ |
| Boattail / thrust-structure fairing | `0.55–1.05 m` | Smooth cosine transition to $r = 0.50\text{ m}$ |
| Main cylindrical fuselage | `1.05–4.60 m` | Constant $r = 0.50\text{ m}$ |
| Tangent ogive nose cone + blunt cap | `4.60–6.00 m` | Fineness $L_n/D = 1.40$; closed at $x = 6.00\text{ m}$ |
| Gimbal pivot station $x_g$ | `0.55 m` | Engine-skirt attachment plane |
| Nominal initial CG station $x_{\rm CG}$ | `2.55 m` | Exact match: $\ell_g = x_{\rm CG} - x_g = 2.00\text{ m}$ |

### STL Mesh Topology Verification
- **Files exported**: `rocket_vtvl_body.stl` (`+X` tail→nose for OpenFOAM) and `rocket_vtvl_body_z_up.stl` (`+Z` up for CAD/ParaView viewers), binary STL, 1,372,884 bytes each.
- **Mesh metrics**: `13,730` vertices, `27,456` triangles, **watertight = `True`**, `0` non-manifold edges, `0` unmatched edges.
- **Geometric properties**: enclosed volume `3.8008 m³`, wetted surface area `17.0390 m²`, geometric centroid `(2.9511, 0, 0) m`, bounding box `x ∈ [0.0, 6.0] m`, `y, z ∈ [-0.5, 0.5] m`.

---

## 3. OpenFOAM 14 CFD Setup and Verification

### 3.1 Numerical Configuration
All CFD runs were executed in **OpenFOAM 14 (OpenFOAM Foundation)** on WSL2 Ubuntu 24.04 using 8 MPI ranks (`hierarchical` + `ptscotch` decomposition):
- **Solver**: `foamRun` with `solver incompressibleFluid;` (steady SIMPLE algorithm, `consistent yes;`, `nNonOrthogonalCorrectors 1;`).
- **Turbulence model**: two-equation $k\text{-}\omega$ SST RANS (`momentumTransport`: `simulationType RAS; model kOmegaSST;`) with standard wall functions (`nutkWallFunction`, `kqRWallFunction`, `omegaWallFunction`).
- **Fluid properties (ISA sea level)**: $\rho = 1.225\text{ kg/m}^3$, $\nu = 1.50 \times 10^{-5}\text{ m}^2/\text{s}$ ($Re_D = 1.33 \times 10^6$, $Re_L = 8.00 \times 10^6$ at $U_\infty = 20\text{ m/s}$).
- **Computational domain (half-domain symmetry at $y = 0$)**: $x \in [-18, +30]\text{ m}$, $y \in [0, 18]\text{ m}$, $z \in [-18, +18]\text{ m}$. Solid blockage is `0.06%` at $\alpha = 0^\circ$ and `0.31%` at $\alpha = 90^\circ$.
- **Boundary conditions**: `freestreamVelocity`, `freestreamPressure`, and `freestream` ($k, \omega, \nu_t$, turbulence intensity $I = 2\%$, mixing length $\ell_t = 0.07 D$) on all outer faces; `symmetry` at $y = 0$; `noSlip` and `zeroGradient` pressure on the `rocket` wall.
- **Discretization**: `bounded Gauss linearUpwindV grad(U)` for momentum, `bounded Gauss upwind` for $k$ and $\omega$, `cellLimited Gauss linear 1` for velocity gradients.
- **Force/moment extraction**: OpenFOAM `forces` (body-frame pressure + viscous decomposition about `CofR = (2.55, 0, 0) m`, doubled for full-body symmetry) and `forceCoeffs` (wind-frame cross-check). Final values are averaged over the last 120 iterations (pressure initial residuals converged to $O(10^{-8}\text{–}10^{-7})$).

### 3.2 Mesh Independence Study ($U_\infty = 20\text{ m/s}$, $\alpha = 6^\circ$)

| Mesh | Cells | Solve Time (8 cores) | Max Non-Ortho (deg) | Max Skewness | Avg $y^+$ | $C_D$ | $C_A$ | $C_N$ | $C_m$ | $C_D$ vs. Fine | $C_m$ vs. Fine |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Coarse | 21,681 | 15 s | 53.62 | 2.20 | 759.7 | 0.3703 | 0.3691 | 0.0311 | 0.7384 | +25.34% | −3.57% |
| **Medium (prod.)** | **52,615** | **34 s** | **62.98** | **1.50** | **468.6** | **0.3282** | **0.3287** | **0.0118** | **0.7155** | **+11.08%** | **−6.55%** |
| Fine | 596,761 | 633 s | 64.93 | 1.31 | 364.3 | 0.2954 | 0.2967 | 0.0035 | 0.7657 | 0.00% | 0.00% |

All three meshes passed `checkMesh` (`Mesh OK`). For $C_D$, convergence is monotonic ($r_{21} = 2.247$, $r_{32} = 1.344$, apparent order $p = 2.55$), yielding a **fine-mesh Roache GCI of `2.01%`** (Richardson-extrapolated $C_{D,\rm ext} = 0.2907$) and medium-mesh GCI of `14.28%`. For $C_m$, behavior between coarse, medium, and fine is non-monotonic/oscillatory within a narrow band (`0.7155–0.7657`, medium-to-fine difference `6.55%`). Note that average wall $y^+$ on the medium (`468.6`) and fine (`364.3`) meshes sits at the upper end of the standard log-law wall-function regime; this is explicitly reflected in the downstream aerodynamic-scale uncertainty sweep ($0.5\times, 1.0\times, 1.5\times$) and noted as a limitation. The **medium mesh** was selected for the 18-case parametric sweep to balance accuracy and computational cost (~40 s/case reusing the reconstructed `polyMesh`).

### 3.3 Internal Consistency, Symmetry, and Reynolds-Number Checks
- **Body-frame vs. wind-frame consistency**: maximum residual across all cases is `ΔCD = 2.82 × 10⁻⁷`, `ΔCL = 3.99 × 10⁻⁷`.
- **Axial symmetry at $\alpha = 0^\circ$**: $C_N = +0.000030$, $C_m = -0.000148$.
- **Anti-symmetry ($\alpha = -6^\circ$ vs. $+6^\circ$)**: $C_A = 0.32865$ vs. $0.32874$ (`0.03%` diff); $C_N = -0.01196$ vs. $+0.01178$; $C_m = -0.71513$ vs. $+0.71555$ (`0.06%` diff, exact sign reversal).
- **Reynolds-number check at $\alpha = 6^\circ$**:

| $U_\infty$ (m/s) | $Re_D$ | $C_A$ | $C_N$ | $C_m$ | $C_D$ | Viscous Drag Share (%) |
|---:|---:|---:|---:|---:|---:|---:|
| 5.0 | $3.33 \times 10^5$ | 0.3437 | 0.0139 | 0.7104 | 0.3433 | 18.65% |
| 10.0 | $6.67 \times 10^5$ | 0.3353 | 0.0133 | 0.7120 | 0.3349 | 17.05% |
| 20.0 | $1.33 \times 10^6$ | 0.3287 | 0.0118 | 0.7155 | 0.3282 | 15.57% |
| 30.0 | $2.00 \times 10^6$ | 0.3253 | 0.0110 | 0.7173 | 0.3247 | 14.77% |

Across a 6× velocity span, $C_m$ changes by less than `1.0%` and $C_D$ decreases smoothly by `5.4%` as the viscous share drops from `18.65%` to `14.77%`.

---

## 4. OpenFOAM Aerodynamic Database ($\alpha = 0^\circ\text{–}90^\circ$)

In tail-first powered descent, relative air flows from the **nozzle/tail (`x = 0`) toward the nose (`x = 6 m`)**. OpenFOAM cases at $U_\infty = 20\text{ m/s}$ ($\rho = 1.225\text{ kg/m}^3$) produce the following full-body database (referenced to $S_{\rm ref} = 0.7854\text{ m}^2$, $L_{\rm ref} = 1.00\text{ m}$, $x_{\rm CG} = 2.55\text{ m}$):

| $\alpha$ (deg) | $C_A$ | $C_N$ | $C_m^{\rm OF}$ | $C_D$ | $C_L$ | $x_{\rm CP}$ (m) | $x_{\rm CP}/L$ | Viscous Share (%) | Avg $y^+$ |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0.2520 | 0.0000 | −0.0001 | 0.2520 | 0.0000 | — | — | 17.27 | 431.6 |
| 2 | 0.2665 | −0.0206 | 0.2745 | 0.2656 | −0.0299 | — | — | 16.30 | 437.6 |
| 4 | 0.2927 | −0.0212 | 0.5207 | 0.2905 | −0.0415 | — | — | 16.29 | 460.6 |
| 6 | 0.3287 | 0.0118 | 0.7155 | 0.3282 | −0.0226 | — | — | 15.57 | 468.6 |
| 8 | 0.3609 | 0.0604 | 0.8927 | 0.3658 | 0.0096 | −12.24 | — | 14.97 | 470.4 |
| 10 | 0.3908 | 0.1103 | 1.0636 | 0.4040 | 0.0407 | −7.10 | — | 14.40 | 471.7 |
| 12 | 0.4199 | 0.1704 | 1.2401 | 0.4461 | 0.0793 | −4.73 | — | 13.63 | 469.9 |
| 20 | 0.4197 | 0.5237 | 1.6757 | 0.5735 | 0.3485 | −0.65 | — | 14.04 | 457.5 |
| 30 | 0.2877 | 1.1699 | 1.9813 | 0.8341 | 0.8693 | 0.856 | 0.143 | 20.20 | 454.4 |
| 45 | 0.0738 | 2.2782 | 2.1964 | 1.6631 | 1.5587 | 1.586 | 0.264 | 67.36 | 456.5 |
| 60 | −0.1573 | 3.2120 | 2.0916 | 2.7031 | 1.7422 | 1.899 | 0.316 | −23.24 | 453.7 |
| 75 | −0.2339 | 3.3982 | 1.5624 | 3.2219 | 1.1055 | 2.090 | 0.348 | −7.57 | 423.0 |
| 80 | −0.2139 | 3.3661 | 0.9635 | 3.2778 | 0.7952 | 2.264 | 0.377 | −5.44 | 420.2 |
| 85 | −0.1568 | 3.3156 | 0.0695 | 3.2894 | 0.4452 | 2.529 | 0.422 | −4.05 | 425.9 |
| 90 | 0.3993 | 3.4670 | −2.0298 | 3.4670 | −0.3993 | 3.135 | 0.523 | −1.30 | 431.8 |

*(At $\alpha \le 6^\circ$, $|C_N|$ is tiny due to near-cancellation between blunt-tail stagnation and slender-body nose downwash, creating a pure Munk destabilizing couple; $x_{\rm CP}$ is omitted where $|C_N| < 0.05$.)*

Key physical observations:
- For **$\alpha = 0^\circ\text{–}85^\circ$**, positive $C_m^{\rm OF}$ confirms the well-known **static pitch instability of a finless tail-first rocket**: flow impingement on the bluff tail combined with suction on the downstream tapered nose produces a strong overturning moment. Two fill-in cases at $\alpha = 80^\circ$ and $85^\circ$ cleanly resolved the zero-crossing of $C_m$ where $x_{\rm CP}$ marches across the CG ($x_{\rm CG} = 2.550\text{ m}$).
- At **$\alpha = 90^\circ$** (pure lateral crossflow, $U_X = 0$), the nose-end area exceeds the tapered aft-end area, shifting $x_{\rm CP}$ above the CG (`3.135 m`) and flipping $C_m$ negative (`−2.030`). An accompanying step in $C_A$ from `−0.157` ($\alpha = 85^\circ$) to `+0.399` ($\alpha = 90^\circ$) reflects the transition to symmetric blunt-end separation at zero axial inflow in steady RANS.
- Note on flight-envelope coverage: across all simulations up to $V_w = 15\text{ m/s}$, `0.00%` of time steps exceeded $\alpha = 90^\circ$; even at $V_w = 18\text{ m/s}$, only `0.01%–0.05%` of steps did so.

---

## 5. CFD-to-Dynamics Coupling and Verification

### 5.1 Coupled Equations of Motion
With pitch $\theta$ measured clockwise from vertical `+z` toward `+x`, the body axial unit vector is $\hat{e}_b = (\sin\theta, \cos\theta)$ and normal unit vector is $\hat{e}_n = (\cos\theta, -\sin\theta)$. For atmospheric wind velocity $\vec{V}_{\rm air} = (w_x, 0)$ and rocket velocity $(v_x, v_z)$, the incoming freestream relative to the vehicle is $\vec{V}_\infty = \vec{V}_{\rm air} - \vec{V}_{\rm rocket} = (w_x - v_x, -v_z)$, with $U_X = \vec{V}_\infty \cdot \hat{e}_b$, $U_Z = \vec{V}_\infty \cdot \hat{e}_n$, $V_{\rm rel} = \|\vec{V}_\infty\|$, and $\alpha = \operatorname{atan2}(|U_Z|, U_X)$. Using ISA troposphere density $\rho(z)$ and dynamic pressure $q = \frac{1}{2}\rho(z) V_{\rm rel}^2$:

$$F_A = q S_{\rm ref} C_A(\alpha), \qquad F_N = \operatorname{sgn}(U_Z)\, q S_{\rm ref} C_N(\alpha), \qquad M_a = -\operatorname{sgn}(U_Z)\, q S_{\rm ref} L_{\rm ref} C_m^{\rm OF}(\alpha) - \Delta x_{\rm CG} F_N$$

$$F_{a,x} = F_A \sin\theta + F_N \cos\theta, \qquad F_{a,z} = F_A \cos\theta - F_N \sin\theta$$

$$m\dot{v}_x = T\sin(\theta+\delta) + F_{a,x} + m a_d(t), \qquad m\dot{v}_z = T\cos(\theta+\delta) - mg + F_{a,z}, \qquad I_{yy}\dot{\omega} = T\ell_g\sin\delta + M_a$$

The minus sign on $M_a$ accounts exactly for the right-handed mapping between the OpenFOAM body frame `(X=axial, Y=left, Z=normal)` and planar clockwise pitch `+θ`. Coefficients are evaluated from a dense `0.05°` lookup table pre-sampled from a shape-preserving `PchipInterpolator` over the OpenFOAM data.

### 5.2 Numerical Verification of Coupled Model
- **Baseline reproduction (`exp1_baseline_ou_no_aero`)**: reproduced the original draft **identically** to three decimal places (`PID: 300/300, mean error = 0.544 m, mean tilt = 0.606°`; `LQR: 299/300, mean error = 1.246 m, mean tilt = 0.458°`).
- **Sign & symmetry unit tests**:
  - `crosswind_lateral_force_sign`: **PASS** ($F_{a,x} = +371.67\text{ N}$ for $+15\text{ m/s}$ rightward crosswind at $\alpha = 90^\circ$).
  - `aero_crosswind_antisymmetry`: **PASS** (exact `0.00e+00` residual between $+10$ and $-10\text{ m/s}$).
  - `cg_shift_moment_transfer`: **PASS** (exact `0.00e+00` residual for $\Delta x_{\rm CG} = +0.25\text{ m}$).
  - `tail_first_vertical_drag_sign`: raw OpenFOAM $\alpha = 0^\circ$ case yielded $F_{a,z} = +48.03\text{ N}$ upward drag with a negligible residual lateral force $F_{a,x} = 0.0058\text{ N}$ and moment $M_a = 0.028\text{ N}\cdot\text{m}$ (from raw $C_N = 0.00003$, $C_m = -0.00015$).
- **Timestep convergence with CFD aero ON** ($w_x = 8\text{ m/s}$, $\Delta t = 0.01$ vs. $0.005\text{ s}$):
  - PID: $|\Delta \text{err}| = 0.0001\text{ m}$, $|\Delta v_{\rm TD}| = 0.0054\text{ m/s}$, $|\Delta \theta_{\rm TD}| = 0.0005^\circ$, mass residual `6.11 × 10⁻¹² kg`.
  - LQR: $|\Delta \text{err}| = 0.0318\text{ m}$, $|\Delta v_{\rm TD}| = 0.0090\text{ m/s}$, $|\Delta \theta_{\rm TD}| = 0.0006^\circ$, mass residual `6.57 × 10⁻¹² kg`.

---

## 6. Coupled Simulation Results

### 6.1 Summary Across Key Paired Experiments ($n = 300$ matched pairs per condition)

| Condition | Controller | Successes | Rate (%) | Wilson 95% CI | Mean Err (m) | TD Speed (m/s) | TD Tilt (deg) | Propellant (kg) | Max $|\theta|$ (deg) | Peak $\alpha$ (deg) | Peak $|F_a|$ (N) | Peak $|M_a|$ (N·m) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Exp 1: Baseline OU, No Aero | PID | 300/300 | 100.00 | [98.74, 100.00] | 0.544 | 1.050 | 0.606 | 208.65 | 10.90 | 0.0 | 0.0 | 0.0 |
| Exp 1: Baseline OU, No Aero | LQR | 299/300 | 99.67 | [98.14, 99.94] | 1.246 | 1.078 | 0.458 | 208.40 | 7.72 | 0.0 | 0.0 | 0.0 |
| Exp 5: Baseline OU, CFD Aero | PID | 300/300 | 100.00 | [98.74, 100.00] | 0.543 | 1.042 | 0.606 | 209.67 | 10.93 | 15.3 | 110.2 | 259.3 |
| Exp 5: Baseline OU, CFD Aero | LQR | 299/300 | 99.67 | [98.14, 99.94] | 1.249 | 1.080 | 0.456 | 208.46 | 7.64 | 16.6 | 100.0 | 228.9 |
| Exp 2: Calm Air, No Aero | PID | 300/300 | 100.00 | [98.74, 100.00] | 0.400 | 1.041 | 0.037 | 208.64 | 10.88 | 0.0 | 0.0 | 0.0 |
| Exp 2: Calm Air, No Aero | LQR | 300/300 | 100.00 | [98.74, 100.00] | 0.095 | 1.042 | 0.039 | 208.42 | 7.91 | 0.0 | 0.0 | 0.0 |
| Exp 2: Calm Air, CFD Aero | PID | 300/300 | 100.00 | [98.74, 100.00] | 0.392 | 1.032 | 0.036 | 209.66 | 10.92 | 15.2 | 116.6 | 264.3 |
| Exp 2: Calm Air, CFD Aero | LQR | 300/300 | 100.00 | [98.74, 100.00] | 0.130 | 1.044 | 0.043 | 208.50 | 7.84 | 12.9 | 106.7 | 234.6 |
| Exp 3: Wind, No Aero (Case A) | PID | 300/300 | 100.00 | [98.74, 100.00] | 0.431 | 1.042 | 0.039 | 208.69 | 11.41 | 0.0 | 0.0 | 0.0 |
| Exp 3: Wind, No Aero (Case A) | LQR | 300/300 | 100.00 | [98.74, 100.00] | 0.101 | 1.042 | 0.044 | 208.44 | 8.57 | 0.0 | 0.0 | 0.0 |
| **Exp 3: Wind, CFD Aero (Case B)** | **PID** | **299/300** | **99.67** | **[98.14, 99.94]** | **0.721** | **1.033** | **0.235** | **210.13** | **11.46** | **76.2** | **373.7** | **500.8** |
| **Exp 3: Wind, CFD Aero (Case B)** | **LQR** | **271/300** | **90.33** | **[86.46, 93.19]** | **2.117** | **1.056** | **0.290** | **208.52** | **8.47** | **75.2** | **353.0** | **495.1** |

### 6.2 Paired Bootstrap Differences (LQR minus PID, 10,000 resamples)

| Condition | $\Delta$ Success (pp) | 95% CI (pp) | $\Delta$ Error (m) | 95% CI (m) | $\Delta$ Propellant (kg) | $\Delta$ Max $|\theta|$ (deg) |
|---|---:|---:|---:|---:|---:|---:|
| Exp 1: Baseline OU, No Aero | −0.33 | [−1.00, 0.00] | +0.702 | [+0.594, +0.814] | −0.244 | −3.175 |
| Exp 5: Baseline OU, CFD Aero | −0.33 | [−1.00, 0.00] | +0.706 | [+0.601, +0.816] | −1.206 | −3.290 |
| Exp 2: Calm Air, No Aero | 0.00 | [0.00, 0.00] | −0.305 | [−0.353, −0.260] | −0.217 | −2.969 |
| Exp 2: Calm Air, CFD Aero | 0.00 | [0.00, 0.00] | −0.263 | [−0.305, −0.224] | −1.164 | −3.086 |
| Exp 3: Wind, No Aero (Case A) | 0.00 | [0.00, 0.00] | −0.330 | [−0.377, −0.285] | −0.251 | −2.838 |
| **Exp 3: Wind, CFD Aero (Case B)** | **−9.33** | **[−12.67, −6.33]** | **+1.395** | **[+1.188, +1.619]** | **−1.609** | **−2.993** |

In **Exp 3 (Case B)**, the paired contingency table is: both succeeded `271`, **PID only `28`**, **LQR only `0`**, neither `1`. Every single failure (`1` PID, `29` LQR) violated only the horizontal landing-error bound ($|x_{\rm touch}| > 5\text{ m}$); zero runs failed on touchdown speed, touchdown tilt, or ground contact.

### 6.3 Crosswind-Speed Sensitivity Sweep with CFD Aero ($n = 100$ pairs/level)

| Mean $V_w$ (m/s) | PID Success (%) [95% CI] | LQR Success (%) [95% CI] | PID Mean Err (m) | LQR Mean Err (m) | Peak $|F_a|$ (N, PID/LQR) | Peak $|M_a|$ (N·m, PID/LQR) |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 100% [96.3, 100.0] | 100% [96.3, 100.0] | 0.39 | 0.12 | 105 / 92 | 250 / 216 |
| 3 | 100% [96.3, 100.0] | 100% [96.3, 100.0] | 0.43 | 0.73 | 159 / 138 | 336 / 323 |
| 6 | 100% [96.3, 100.0] | 100% [96.3, 100.0] | 0.66 | 2.04 | 293 / 271 | 463 / 457 |
| 9 | 100% [96.3, 100.0] | 92% [85.0, 95.9] | 1.06 | 3.79 | 524 / 502 | 603 / 599 |
| 12 | 100% [96.3, 100.0] | **12% [7.0, 19.8]** | 1.72 | 6.34 | 847 / 802 | 764 / 756 |
| 15 | 100% [96.3, 100.0] | **1% [0.2, 5.5]** | 2.43 | 9.47 | 1274 / 1223 | 958 / 944 |
| 18 | 97% [91.6, 99.0] | **0% [0.0, 3.7]** | 3.32 | 12.50 | 1700 / 1633 | 1131 / 1114 |

### 6.4 Aerodynamic-Scale and CG-Shift Uncertainty ($n = 100$ pairs, Exp 3 wind)

| Perturbation | PID Success | PID Mean Err (m) | LQR Success | LQR Mean Err (m) | Mean Peak $|M_a|$ (N·m, PID) |
|---|---:|---:|---:|---:|---:|
| $0.5\times$ aero forces/moments | 100/100 | 0.509 | 99/100 | 0.978 | 252.4 |
| $1.0\times$ nominal CFD aero | 100/100 | 0.658 | 92/100 | 1.973 | 504.1 |
| $1.5\times$ aero forces/moments | 100/100 | 0.860 | 82/100 | 2.993 | 755.7 |
| $\Delta x_{\rm CG} = -0.25\text{ m}$ (toward tail) | 100/100 | 0.636 | 95/100 | 1.877 | 422.0 |
| $\Delta x_{\rm CG} = +0.25\text{ m}$ (toward nose) | 100/100 | 0.681 | 90/100 | 2.069 | 589.6 |

Shifting the CG forward toward the nose increases the destabilizing moment arm $(x_{\rm CG} - x_{\rm CP})$ across the dominant tail-first operating range ($\alpha < 85^\circ$), raising peak aerodynamic pitching moment by `~40%` (`422 → 590 N·m`) and modestly worsening LQR accuracy (`95% → 90%`).

---

## 7. Discussion

Three central findings emerge from the CFD-coupled study:

1. **Why physical wind coupling matters more than simply adding drag to OU acceleration.** In `exp5` (adding CFD aerodynamics to the original zero-wind OU-acceleration draft), landing error and success rates barely shifted (`Δerr < 0.003 m`; both `300/300` vs. `299/300`), though propellant increased by `+1.02 kg` for PID vs. `+0.06 kg` for LQR. Only when OpenFOAM aerodynamics are coupled to a **physical relative wind velocity** (`exp3`) do sustained lateral normal force and destabilizing pitching moment alter controller rankings substantially.
2. **Root mechanism of the controller ranking reversal.** Neither controller includes lateral integral action, so both develop a steady-state horizontal drift offset under crosswind. Inspecting the implemented unsaturated feedback gains explains the quantitative gap immediately:
   - Effective horizontal-position gain ($x \to \delta$): PID = `0.0300 rad/m` vs. LQR = `0.00729 rad/m` (**PID `4.12×` stiffer**).
   - Effective lateral-velocity gain ($v_x \to \delta$): PID = `0.2500 rad/(m/s)` vs. LQR = `0.06714 rad/(m/s)` (**PID `3.72×` stiffer**).
   - Attitude/rate gains: PID `2.50` / `1.80` vs. LQR `2.18` / `0.95` (`1.15×` / `1.90×`).
   
   Because hover-linearized LQR omitted aerodynamic forces/moments and used conservative lateral state weights (`x_scale = 20 m`, `Q_x = 1`), it was nearly 4× softer laterally, resulting in lower pitch peaks (`−2.99°`) and slightly less propellant (`−1.61 kg`) at the cost of a severe crosswind landing-error cliff above `9 m/s`. **This does not prove universal PID superiority over LQR**; re-tuning LQR weights, adding integral action, or employing disturbance-observer / gain-scheduled LQR would directly address that offset.
3. **Practical guidance for VTVL design studies.** Incorporating even a steady-RANS, plume-off aerodynamic database reveals failure modes (tail-first pitch instability, steady crosswind drift beyond landing-pad limits, CG-migration sensitivity) that are completely invisible in vacuum rigid-body comparisons.

---

## 8. Limitations

While adding OpenFOAM 14 CFD resolves the baseline paper's complete omission of aerodynamics, important boundaries remain:
- **Quasi-steady aerodynamics**: steady RANS ignores unsteady vortex shedding, dynamic pitch-rate damping ($C_{mq}$), and angular hysteresis, particularly at high $\alpha$.
- **Plume-off external flow**: retro-propulsive exhaust plumes dramatically alter base pressure, separation, and axial drag during powered descent; our closed nozzle cap is a plume-off baseline only.
- **Wall-function resolution**: average wall $y^+$ (`468.6` medium, `364.3` fine) lies at the top of the standard log-law range; boundary-layer-resolved ($y^+ \approx 1$) meshes and transient DDES/LES would refine separated-wake fidelity.
- **Representative geometry & mass model**: the vehicle is a generic finless demonstrator (no grid fins or landing legs), with constant $I_{sp} = 300\text{ s}$ and linear inertia scaling rather than a coupled slosh/tank mass-property model.
- **Planar rigid-body & actuator simplifications**: omits 3-D cross-coupling, engine thrust lag, gimbal rate limits/backlash, sensor noise/latency, structural flexibility, terrain, and landing-leg contact dynamics.
- **Fairness of controller tuning**: PID and LQR retain the baseline draft's fixed implementations; unequal effective lateral stiffness drives much of the observed crosswind gap.

---

## 9. Conclusions

A reproducible, open-source CFD-to-control pipeline linking **OpenFOAM 14** ($k\text{-}\omega$ SST RANS, watertight VTVL STL, 3-level mesh study, $\alpha = 0^\circ\text{–}90^\circ$ database) to a **variable-mass planar powered-descent Monte Carlo study** was executed and verified. Incorporating CFD-informed aerodynamics under physical atmospheric crosswinds **reverses the relative landing-accuracy ranking** of the two implemented controllers: LQR leads in calm air (`0.130 m` vs. `0.392 m`), whereas PID maintains `99.67%` success (`0.721 m`) against LQR's `90.33%` (`2.117 m`) under random crosswinds (`w_0 ~ N(0, 6 m/s)`), and crosses over sharply above `9 m/s`. The complete geometry, OpenFOAM 14 dictionaries, aerodynamic database, coupled simulator, verification logs, and interactive Plotly dashboards provide a fully traceable, reproducible foundation for extending the work toward plume-on CFD, gain-scheduled/integral LQR, and 6-DOF flight simulation.

---

## Addendum — Full 3-D Transient Crosswind Verification (`Openfoam sim results/`)

After completing the 21 steady-state runs, an additional **full 3-D transient (time-accurate) OpenFOAM 14 `PIMPLE` simulation** (`kOmegaSST` URANS, `backward` time scheme, `97,312` cells, `max skewness = 1.12`, **no** `y = 0` symmetry wall so lateral wakes can oscillate freely across `±Y`) was executed at pure crosswind (`α = 90°`, `U∞ = 20 m/s`, `t = 0.00–2.00 s`, `100` saved 3-D field frames every `0.02 s`, `251` force samples).

| Metric (`α = 90°`, `U = 20 m/s`) | Steady Half-Domain (`52,615` cells) | Full 3-D Transient (`97,312` cells, `t = 2.00 s`) | Difference / Note |
|---|---:|---:|---|
| Axial Force `Fx` (`CA`) | `+76.8 N` (`+0.399`) | **`−8.4 N` (`−0.044`)** | Eliminates the `90°` steady jump; physically near zero |
| Crosswind Drag `Fz` (`CD = CN`) | `667.1 N` (`3.467`) | **`892.9 N` (`4.640`)** | **`+33.8%`** (startup peak `1,378.6 N` at `t = 0.08 s`; bracketed by `1.5×` sweep) |
| Pitching Moment `My` (`Cm`) | `−390.6 N·m` (`−2.030`) | **`−323.8 N·m` (`−1.683`)** | **`−17.1%`**, same negative sign past `85°` |
| Center of Pressure `xCP` | `3.135 m` | **`2.913 m`** | Within `3.8 cm` of geometric centroid (`2.951 m`) |
| Lateral Shedding Force `Fy` | `0 N` (wall-blocked) | **`−14.0` to `+83.0 N`** | Late-time `t ≥ 1.0 s`: `−10.0` to `+7.3 N` (`std = 4.7 N`, URANS-damped) |

Because the `+33.8%` higher crosswind drag sits comfortably inside the `1.5×` aerodynamic uncertainty test (Section 6.4: PID `100/100`, LQR `82/100`), the transient verification strengthens rather than alters the controller-ranking reversal conclusion. The coupled Python database (`data/aero_database.csv`) remains on the consistent 15-angle steady sweep; extending full 3-D transient runs across all angles (ideally with DES/LES and an active exhaust plume) is recommended future work.

---

## Declaration of Generative AI and AI-Assisted Technologies

During the preparation of this work, the author used Google Antigravity (powered by Gemini) to assist with generating parametric rocket geometry and STL export scripts, setting up and automating OpenFOAM 14 simulation case files, writing Python scripts for CFD data parsing, coupled flight simulation, statistical analysis, plotting, and video rendering, drafting and simplifying manuscript prose for clarity, and formatting the Word documents. All aerodynamic simulations and flight-control trials were executed directly in OpenFOAM 14 and Python on the author's local workstation rather than fabricated by the AI tool. After using this tool, the author reviewed, checked, and edited the code, numerical outputs, figures, references, and manuscript text as needed and takes full responsibility for the accuracy and integrity of the final publication.

---

## Generated Artifacts & Reproducibility Index

| Category | File | Description |
|---|---|---|
| Rocket STL | `geometry/rocket_vtvl_body.stl` | Watertight binary STL (`+X` tail→nose, OpenFOAM) |
| Rocket STL (CAD) | `geometry/rocket_vtvl_body_z_up.stl` | Watertight binary STL (`+Z` up, CAD/viewer) |
| Geometry Spec | `geometry/rocket_geometry_spec.json` | Exact dimensions & topology checks |
| Geometry Preview | `geometry/rocket_geometry_preview.html` | Interactive Plotly 2-D profile + 3-D STL viewer |
| OpenFOAM Case | `openfoam_case_reference/` | Complete standalone OpenFOAM 14 case template |
| Aero Database | `data/aero_database.csv` | Full 15-angle ($0^\circ\text{–}90^\circ$) $C_A, C_N, C_m, C_D, C_L, x_{\rm CP}$ table |
| Mesh Study | `data/mesh_independence_summary.csv`, `mesh_independence_gci.json` | Coarse/Medium/Fine results + Roache GCI |
| Coupled Data | `data/coupled_trials_all.csv`, `coupled_summary_all.csv`, `coupled_paired_comparisons.csv` | All paired trials, Wilson & bootstrap CIs |
| Sensitivity Data | `data/wind_speed_sensitivity_cfd.csv`, `aero_uncertainty_sensitivity.csv` | $n = 100$ wind sweep & aero/CG uncertainty |
| Verification | `data/coupled_verification.json`, `cfd_validation_summary.json` | Unit tests, `dt`-convergence, residual checks |
| Figures (Plotly + PDF/PNG) | `figures/fig1_pressure_contours.*` .. `fig5_controller_comparison.*` | All 5 publication figures |
| **Full 3-D Transient Run** | `Openfoam sim results/` | 100-frame full 3-D `PIMPLE` crosswind run (`α = 90°`, `97,312` cells, `t = 0–2.00 s`) |
| **Transient Force Data** | `data/transient_alpha90_forces.csv`, `transient_alpha90_summary.json` | 251 force/moment samples + comparison vs. steady `α = 90°` |
| **Transient Figure & Video** | `figures/fig6_transient_crosswind.*`, `rocket_vortex_shedding_hd.mp4` | 4-panel transient plot + 1920×1080 H.264 wake video |
| **Interactive Dashboard** | `figures/cfd_rocket_dashboard.html` | Unified tabbed browser dashboard (includes Fig 6 & HD video) |
