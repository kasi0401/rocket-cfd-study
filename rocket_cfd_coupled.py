#!/usr/bin/env python3
"""CFD-coupled planar reusable-rocket powered-descent simulation: PID vs LQR.

Extends the baseline manuscript simulation (`baseline/code/rocket_landing_research.py`)
by coupling the OpenFOAM 14 steady RANS (k-omega SST) aerodynamic database
(`data/aero_database.csv`: CA, CN, Cm vs tail-first angle of attack alpha).

Experimental Design
-------------------
1. exp1_baseline_repro     : Exact baseline draft reproduction (OU accel 0.15 m/s^2, no aero, n=300 pairs)
2. exp2_calm_2x2           : Calm air (V_wind=0), Case A (no aero) vs Case B (CFD aero), n=300 pairs
3. exp3_wind_2x2           : Physical atmospheric crosswind (w0~N(0,6), gust σ=2.5 m/s),
                             Case A (no aero) vs Case B (CFD aero), n=300 pairs  [PRIMARY NEW STUDY]
4. exp4_wind_sensitivity   : Crosswind speed sweep V_w in {0,3,6,9,12,15,18} m/s with CFD aero,
                             n=100 paired trials per level (tight Wilson 95% CIs)
5. exp5_ou_with_aero       : Draft's OU accel (0.15 m/s^2) WITH vs WITHOUT CFD aero, n=300 pairs
6. exp6_aero_uncertainty   : Plume-off / mesh uncertainty sweep (aero scale 0.5x, 1.0x, 1.5x)
                             and CG offset (-0.25, 0, +0.25 m) under wind scenario, n=100 pairs each

All controller equations, gains, reference trajectory, initial-condition distributions,
actuator bounds, semi-implicit Euler integrator, touchdown interpolation, and success
thresholds match the baseline manuscript identically.
"""
from __future__ import annotations

import csv
import json
import math
import platform
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy.interpolate import PchipInterpolator
from scipy.linalg import solve_discrete_are
from scipy.signal import cont2discrete


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


# ------------------------------ Configuration ------------------------------
@dataclass(frozen=True)
class Config:
    seed: int = 20261010
    trials: int = 300
    sensitivity_trials: int = 100
    dt_s: float = 0.02
    max_time_s: float = 50.0
    gravity_m_s2: float = 9.81
    initial_mass_kg: float = 2000.0
    dry_mass_fraction: float = 0.60
    inertia_at_initial_mass_kg_m2: float = 2500.0
    gimbal_arm_m: float = 2.0
    max_thrust_N: float = 40000.0
    max_gimbal_deg: float = 20.0
    specific_impulse_s: float = 300.0
    initial_altitude_m: float = 500.0
    initial_vertical_speed_m_s: float = -20.0
    reference_braking_accel_m_s2: float = 1.5
    initial_x_std_m: float = 20.0
    initial_vx_std_m_s: float = 5.0
    initial_pitch_std_deg: float = 5.0
    # Baseline OU horizontal acceleration disturbance
    wind_accel_stationary_std_m_s2: float = 0.15
    wind_correlation_time_s: float = 1.5
    # Physical atmospheric wind velocity model (CFD-coupled study)
    atm_mean_wind_std_m_s: float = 6.0
    atm_gust_std_m_s: float = 2.5
    atm_gust_tau_s: float = 2.0
    # Vehicle aerodynamic reference dimensions (matching rocket_vtvl_body.stl)
    S_ref_m2: float = math.pi * 1.0 ** 2 / 4.0
    L_ref_m: float = 1.0
    nominal_cg_x_m: float = 2.55
    # Study-defined success thresholds (matching baseline manuscript)
    success_landing_error_m: float = 5.0
    success_touchdown_speed_m_s: float = 3.0
    success_touchdown_tilt_deg: float = 5.0
    # LQR scaling (matching baseline manuscript)
    lqr_x_scale_m: float = 20.0
    lqr_z_scale_m: float = 30.0
    lqr_vx_scale_m_s: float = 5.0
    lqr_vz_scale_m_s: float = 5.0
    lqr_theta_scale_deg: float = 10.0
    lqr_omega_scale_deg_s: float = 10.0
    lqr_delta_thrust_scale_N: float = 8000.0
    lqr_gimbal_scale_deg: float = 10.0


CFG = Config()
G = CFG.gravity_m_s2
DT = CFG.dt_s
NSTEPS = int(round(CFG.max_time_s / DT))
M0 = CFG.initial_mass_kg
MDRY = M0 * CFG.dry_mass_fraction
T_HOVER0 = M0 * G
GIMBAL_MAX = math.radians(CFG.max_gimbal_deg)


# ------------------------------ Aero Database ------------------------------
class AeroModel:
    """Smooth shape-preserving interpolator for the OpenFOAM aerodynamic database.

    Uses PchipInterpolator over alpha_mag in [0, 90] deg from OpenFOAM 14 steady RANS.
    For rare transient angles > 90 deg (e.g., slight climb or extreme gust), smoothly
    mirrors around 90 deg assuming nose-first axial reversal (flagged in diagnostics).
    """

    def __init__(self, csv_path: Path) -> None:
        df = pd.read_csv(csv_path).sort_values("Alpha_deg")
        alphas = df["Alpha_deg"].to_numpy(dtype=float)
        ca = df["CA"].to_numpy(dtype=float)
        cn = df["CN"].to_numpy(dtype=float)
        cm = df["Cm_OF"].to_numpy(dtype=float)
        self.alpha_deg = alphas
        ca_pchip = PchipInterpolator(alphas, ca, extrapolate=False)
        cn_pchip = PchipInterpolator(alphas, cn, extrapolate=False)
        cm_pchip = PchipInterpolator(alphas, cm, extrapolate=False)
        # Pre-sample PCHIP onto a dense 0.05 deg LUT for ~200x faster scalar evaluation
        self._lut_step = 0.05
        self._lut_inv_step = 20.0
        grid = np.linspace(0.0, 90.0, 1801)
        self._ca_lut = ca_pchip(grid).tolist()
        self._cn_lut = cn_pchip(grid).tolist()
        self._cm_lut = cm_pchip(grid).tolist()
        self.ca_90 = float(ca[-1])
        self.cn_90 = float(cn[-1])
        self.cm_90 = float(cm[-1])

    def _lut_eval(self, a_deg: float) -> Tuple[float, float, float]:
        if a_deg <= 0.0:
            return self._ca_lut[0], self._cn_lut[0], self._cm_lut[0]
        if a_deg >= 90.0:
            return self._ca_lut[1800], self._cn_lut[1800], self._cm_lut[1800]
        pos = a_deg * self._lut_inv_step
        i = int(pos)
        f = pos - i
        return (
            self._ca_lut[i] + f * (self._ca_lut[i + 1] - self._ca_lut[i]),
            self._cn_lut[i] + f * (self._cn_lut[i + 1] - self._cn_lut[i]),
            self._cm_lut[i] + f * (self._cm_lut[i + 1] - self._cm_lut[i]),
        )

    @staticmethod
    def isa_density(z_m: float) -> float:
        """ISA troposphere density rho(z) in kg/m^3."""
        z_clamped = max(0.0, min(11000.0, z_m))
        return 1.225 * (1.0 - 2.25577e-5 * z_clamped) ** 4.25588

    def coeffs(self, alpha_mag_deg: float) -> Tuple[float, float, float, bool]:
        """Return (CA, CN, Cm_OF, was_clamped_over_90)."""
        if alpha_mag_deg <= 90.0:
            ca, cn, cm = self._lut_eval(alpha_mag_deg)
            return ca, cn, cm, False
        # Nose-first fallback mirror beyond 90 deg (tracked and reported explicitly)
        ca, cn, cm = self._lut_eval(180.0 - alpha_mag_deg)
        return -ca, cn, -cm, True

    def forces_and_moment(
        self,
        z_m: float,
        vx: float,
        vz: float,
        theta: float,
        wx: float,
        wz: float = 0.0,
        aero_scale: float = 1.0,
        cg_shift_m: float = 0.0,
    ) -> Tuple[float, float, float, float, float, float, bool]:
        """Compute world-frame (Fa_x, Fa_z, Ma_world, alpha_deg, Vrel, q_Pa, over90).

        Sign convention (verified by unit tests):
          - Freestream air velocity seen by rocket: V_inf = V_air - V_rocket = (wx - vx, wz - vz)
          - Body axial unit vector (tail->nose): e_b = (sin(theta), cos(theta))
          - Body normal unit vector (rightward when upright): e_n = (cos(theta), -sin(theta))
          - U_X = V_inf . e_b, U_Z = V_inf . e_n
          - F_A = q*S*CA along +e_b; F_N = sign(U_Z)*q*S*CN along +e_n
          - M_a (world +theta clockwise) = -sign(U_Z)*q*S*L*Cm_OF - cg_shift_m * F_N
            (Since OpenFOAM right-handed +Y is opposite to world +y_into_page, and
             shifting CG forward by +cg_shift_m reduces (x_cp - x_cg) by cg_shift_m!)
        """
        vix = wx - vx
        viz = wz - vz
        v_rel = math.hypot(vix, viz)
        if v_rel < 1e-6:
            return 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, False
        st, ct = math.sin(theta), math.cos(theta)
        u_x = vix * st + viz * ct
        u_z = vix * ct - viz * st
        alpha_deg = math.degrees(math.atan2(abs(u_z), u_x))
        s_n = 1.0 if u_z >= 0.0 else -1.0
        ca, cn, cm_of, over90 = self.coeffs(alpha_deg)
        rho = self.isa_density(z_m)
        q = 0.5 * rho * v_rel * v_rel
        qS = q * CFG.S_ref_m2 * aero_scale
        f_a = qS * ca
        f_n = s_n * qS * cn
        m_y_of = s_n * qS * CFG.L_ref_m * cm_of
        # Convert OpenFOAM moment to world +theta clockwise, plus exact CG shift transfer:
        # M_world(x_cg + dx) = M_world(x_cg) - dx * F_N
        m_a = -m_y_of - cg_shift_m * f_n
        fa_x = f_a * st + f_n * ct
        fa_z = f_a * ct - f_n * st
        return fa_x, fa_z, m_a, alpha_deg, v_rel, q, over90


# ------------------------------ Utilities ----------------------------------
def wrap_angle(rad: float) -> float:
    return math.atan2(math.sin(rad), math.cos(rad))


def write_csv(path: Path, rows: List[dict]) -> None:
    if not rows:
        return
    fieldnames = list(dict.fromkeys(key for row in rows for key in row.keys()))
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def wilson_interval(successes: int, n: int, z: float = 1.959963984540054) -> Tuple[float, float]:
    if n == 0:
        return float("nan"), float("nan")
    p = successes / n
    den = 1.0 + z * z / n
    centre = (p + z * z / (2.0 * n)) / den
    half = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def bootstrap_mean_ci(values: np.ndarray, rng: np.random.Generator, reps: int = 10000) -> Tuple[float, float]:
    x = np.asarray(values, dtype=float)
    x = x[np.isfinite(x)]
    if len(x) < 2:
        return float("nan"), float("nan")
    means = np.empty(reps)
    chunk = 500
    for start in range(0, reps, chunk):
        n = min(chunk, reps - start)
        idx = rng.integers(0, len(x), size=(n, len(x)))
        means[start:start + n] = x[idx].mean(axis=1)
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


# ------------------------------ Reference ----------------------------------
def build_reference(dt_s: float = DT, nsteps: int = NSTEPS) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    z = np.zeros(nsteps + 1)
    vz = np.zeros(nsteps + 1)
    az = np.zeros(nsteps + 1)
    z[0] = CFG.initial_altitude_m
    vmax = abs(CFG.initial_vertical_speed_m_s)
    abrake = CFG.reference_braking_accel_m_s2
    v_touch = 1.0
    vz[0] = -min(vmax, math.sqrt(v_touch * v_touch + 2.0 * abrake * z[0]))
    for k in range(nsteps):
        if z[k] <= 0.0:
            z[k + 1:] = 0.0
            vz[k + 1:] = -v_touch
            az[k:] = 0.0
            break
        lo, hi = 0.0, z[k]
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            v_mid = -min(vmax, math.sqrt(v_touch * v_touch + 2.0 * abrake * mid))
            if mid - (z[k] + v_mid * dt_s) > 0.0:
                hi = mid
            else:
                lo = mid
        z_next = 0.5 * (lo + hi)
        if z_next <= max(1e-10, v_touch * dt_s * 0.5):
            z_next = 0.0
            v_next = -v_touch
        else:
            v_next = -min(vmax, math.sqrt(v_touch * v_touch + 2.0 * abrake * z_next))
        z[k + 1] = z_next
        vz[k + 1] = v_next
        az[k] = (v_next - vz[k]) / dt_s
        if z_next <= 0.0:
            z[k + 1:] = 0.0
            vz[k + 1:] = -v_touch
            az[k:] = 0.0
            break
    return z, vz, az


def design_discrete_lqr(dt_s: float = DT) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    m, inertia, t_hover = M0, CFG.inertia_at_initial_mass_kg_m2, T_HOVER0
    A = np.zeros((6, 6), dtype=float)
    A[0, 2] = 1.0
    A[1, 3] = 1.0
    A[2, 4] = G
    A[4, 5] = 1.0
    B = np.zeros((6, 2), dtype=float)
    B[2, 1] = G
    B[3, 0] = 1.0 / m
    B[5, 1] = t_hover * CFG.gimbal_arm_m / inertia
    Sx = np.diag([
        CFG.lqr_x_scale_m, CFG.lqr_z_scale_m, CFG.lqr_vx_scale_m_s,
        CFG.lqr_vz_scale_m_s, math.radians(CFG.lqr_theta_scale_deg),
        math.radians(CFG.lqr_omega_scale_deg_s),
    ])
    Su = np.diag([CFG.lqr_delta_thrust_scale_N, math.radians(CFG.lqr_gimbal_scale_deg)])
    An = np.linalg.solve(Sx, A @ Sx)
    Bn = np.linalg.solve(Sx, B @ Su)
    Ad, Bd, _, _, _ = cont2discrete((An, Bn, np.eye(6), np.zeros((6, 2))), dt_s, method="zoh")
    Q = np.diag([1.0, 1.0, 1.5, 2.0, 5.0, 1.0])
    R = np.diag([1.0, 1.0])
    P = solve_discrete_are(Ad, Bd, Q, R)
    Kn = np.linalg.solve(R + Bd.T @ P @ Bd, Bd.T @ P @ Ad)
    Kphysical = Su @ Kn @ np.linalg.inv(Sx)
    eig = np.linalg.eigvals(Ad - Bd @ Kn)
    return Kphysical, Ad, eig


Z_REF, VZ_REF, AZ_REF = build_reference(DT, NSTEPS)
K_LQR, LQR_AD, LQR_EIG = design_discrete_lqr(DT)


# ------------------------------ Disturbances -------------------------------
def make_ou(rng: np.random.Generator, sigma: float, tau: float, dt_s: float = DT, nsteps: int = NSTEPS) -> np.ndarray:
    if sigma <= 0.0:
        return np.zeros(nsteps, dtype=float)
    rho = math.exp(-dt_s / tau)
    noise_std = sigma * math.sqrt(max(0.0, 1.0 - rho * rho))
    w = np.zeros(nsteps, dtype=float)
    for k in range(1, nsteps):
        w[k] = rho * w[k - 1] + noise_std * rng.normal()
    return w


# ------------------------------ Controllers --------------------------------
def pid_control(state: np.ndarray, mass: float, k: int, integral: float, z_ref, vz_ref, az_ref, dt_s: float = DT):
    x, z, vx, vz, theta, omega = state
    ev = vz_ref[k] - vz
    kp_v, ki_v = 1.8, 0.035
    integral_candidate = float(np.clip(integral + ev * dt_s, -80.0, 80.0))
    az_cmd = az_ref[k] + kp_v * ev + ki_v * integral_candidate
    theta_ref = float(np.clip(-0.012 * x - 0.10 * vx, -math.radians(15.0), math.radians(15.0)))
    kp_theta, kd_theta = 2.5, 1.8
    gimbal = float(np.clip(kp_theta * wrap_angle(theta_ref - theta) - kd_theta * omega, -GIMBAL_MAX, GIMBAL_MAX))
    cos_term = max(0.35, math.cos(theta + gimbal))
    thrust = float(np.clip(mass * (G + az_cmd) / cos_term, 0.0, CFG.max_thrust_N))
    if (thrust >= CFG.max_thrust_N and ev > 0) or (thrust <= 0 and ev < 0):
        integral_new = integral
    else:
        integral_new = integral_candidate
    return thrust, gimbal, integral_new


def lqr_control(state: np.ndarray, mass: float, k: int, z_ref, vz_ref, az_ref, k_lqr=K_LQR):
    x, z, vx, vz, theta, omega = state
    e = np.array([x, z - z_ref[k], vx, vz - vz_ref[k], wrap_angle(theta), omega])
    delta_t, gamma = -k_lqr @ e
    thrust_ff = mass * (G + az_ref[k])
    thrust = float(np.clip(thrust_ff + delta_t, 0.0, CFG.max_thrust_N))
    gimbal = float(np.clip(gamma, -GIMBAL_MAX, GIMBAL_MAX))
    return thrust, gimbal


# ------------------------------ Simulation ---------------------------------
def simulate(
    controller: str,
    trial_id: int,
    initial: np.ndarray,
    accel_dist: np.ndarray,
    wind_vx: np.ndarray,
    aero: Optional[AeroModel],
    aero_scale: float = 1.0,
    cg_shift_m: float = 0.0,
    dt_s: float = DT,
    z_ref=Z_REF,
    vz_ref=VZ_REF,
    az_ref=AZ_REF,
    k_lqr=K_LQR,
    record_traj: bool = False,
) -> dict:
    nsteps = len(accel_dist)
    state = initial.astype(float).copy()
    mass = M0
    fuel_used = 0.0
    integral = 0.0
    landed = False
    touchdown = None
    failure_reason = "time_limit"
    max_speed = 0.0
    max_abs_wrapped_tilt = 0.0
    max_abs_unwrapped_pitch = abs(state[4])
    max_abs_omega = abs(state[5])
    max_alpha_deg = 0.0
    max_aero_force_N = 0.0
    max_aero_moment_Nm = 0.0
    max_q_Pa = 0.0
    over90_steps = 0
    gimbal_sat_steps = 0
    thrust_sat_steps = 0
    traj_rows = []
    step_count = 0

    for k in range(nsteps):
        x, z, vx, vz, theta, omega = state
        if z <= 0.0 and vz < 0.0:
            landed, touchdown, failure_reason = True, state.copy(), "touchdown"
            break
        if mass <= MDRY + 1e-9:
            failure_reason = "propellant_depleted"
            break

        if controller == "PID":
            thrust, gimbal, integral = pid_control(state, mass, k, integral, z_ref, vz_ref, az_ref, dt_s)
        else:
            thrust, gimbal = lqr_control(state, mass, k, z_ref, vz_ref, az_ref, k_lqr)

        if thrust >= CFG.max_thrust_N - 1e-8:
            thrust_sat_steps += 1
        if abs(gimbal) >= GIMBAL_MAX - 1e-9:
            gimbal_sat_steps += 1

        max_speed = max(max_speed, math.hypot(vx, vz))
        max_abs_wrapped_tilt = max(max_abs_wrapped_tilt, abs(wrap_angle(theta)))
        max_abs_unwrapped_pitch = max(max_abs_unwrapped_pitch, abs(theta))
        max_abs_omega = max(max_abs_omega, abs(omega))

        mdot = thrust / (CFG.specific_impulse_s * G)
        dm = min(mass - MDRY, mdot * dt_s)
        eff_thrust = thrust if dm >= mdot * dt_s - 1e-12 else (dm / dt_s) * CFG.specific_impulse_s * G
        fuel_used += dm
        m_mid = mass - 0.5 * dm
        inertia = CFG.inertia_at_initial_mass_kg_m2 * (m_mid / M0)

        if aero is not None:
            fa_x, fa_z, m_a, alpha_deg, v_rel, q_pa, over90 = aero.forces_and_moment(
                z, vx, vz, theta, wind_vx[k], 0.0, aero_scale=aero_scale, cg_shift_m=cg_shift_m
            )
            max_alpha_deg = max(max_alpha_deg, alpha_deg)
            max_aero_force_N = max(max_aero_force_N, math.hypot(fa_x, fa_z))
            max_aero_moment_Nm = max(max_aero_moment_Nm, abs(m_a))
            max_q_Pa = max(max_q_Pa, q_pa)
            if over90:
                over90_steps += 1
        else:
            fa_x = fa_z = m_a = alpha_deg = v_rel = q_pa = 0.0

        ax = (eff_thrust * math.sin(theta + gimbal) + fa_x) / m_mid + accel_dist[k]
        az = (eff_thrust * math.cos(theta + gimbal) + fa_z) / m_mid - G
        alpha = (eff_thrust * CFG.gimbal_arm_m * math.sin(gimbal) + m_a) / inertia

        old = state.copy()
        vx_new = vx + ax * dt_s
        vz_new = vz + az * dt_s
        omega_new = omega + alpha * dt_s
        state = np.array([x + vx_new * dt_s, z + vz_new * dt_s, vx_new, vz_new, theta + omega_new * dt_s, omega_new])
        mass -= dm
        step_count += 1

        if record_traj:
            traj_rows.append((
                k * dt_s, float(state[0]), float(state[1]), float(state[2]), float(state[3]),
                float(state[4]), float(state[5]), mass, thrust, gimbal, float(wind_vx[k]),
                float(accel_dist[k]), fa_x, fa_z, m_a, alpha_deg, v_rel, q_pa,
            ))

        if state[1] <= 0.0 and state[3] < 0.0:
            denom = old[1] - state[1]
            frac = float(np.clip(old[1] / denom if denom > 1e-12 else 1.0, 0.0, 1.0))
            touchdown = old + frac * (state - old)
            touchdown[1] = 0.0
            landed = True
            failure_reason = "touchdown"
            break
        if abs(state[4]) > 50.0 * math.pi:
            failure_reason = "attitude_divergence"
            break

    if landed and touchdown is not None:
        tx, _, tvx, tvz, ttheta, _ = touchdown
        landing_error = abs(float(tx))
        touchdown_speed = float(math.hypot(tvx, tvz))
        touchdown_tilt = abs(math.degrees(wrap_angle(float(ttheta))))
        success = (
            landing_error <= CFG.success_landing_error_m
            and touchdown_speed <= CFG.success_touchdown_speed_m_s
            and touchdown_tilt <= CFG.success_touchdown_tilt_deg
        )
        failure_reason = "successful_landing" if success else "unsafe_touchdown"
    else:
        landing_error = touchdown_speed = touchdown_tilt = float("nan")
        success = False

    return {
        "Run": trial_id,
        "Controller": controller,
        "Landed": bool(landed),
        "Success": bool(success),
        "FailureReason": failure_reason,
        "LandingError_m": landing_error,
        "TouchdownVelocity_m_s": touchdown_speed,
        "TouchdownTilt_deg": touchdown_tilt,
        "MaxWrappedTilt_deg": math.degrees(max_abs_wrapped_tilt),
        "MaxAbsUnwrappedPitch_deg": math.degrees(max_abs_unwrapped_pitch),
        "MaxAngularRate_deg_s": math.degrees(max_abs_omega),
        "MaxVelocity_m_s": max_speed,
        "PropellantUsed_kg": fuel_used,
        "FinalMass_kg": mass,
        "FlightTime_s": step_count * dt_s,
        "ThrustSaturation_pct": 100.0 * thrust_sat_steps / max(1, step_count),
        "GimbalSaturation_pct": 100.0 * gimbal_sat_steps / max(1, step_count),
        "MaxAlpha_deg": max_alpha_deg,
        "MaxAeroForce_N": max_aero_force_N,
        "MaxAeroMoment_Nm": max_aero_moment_Nm,
        "MaxDynamicPressure_Pa": max_q_Pa,
        "Over90Alpha_pct": 100.0 * over90_steps / max(1, step_count),
        "Trajectory": traj_rows if record_traj else None,
    }


def summarize_condition(records: List[dict], label: str, rng: np.random.Generator) -> Tuple[List[dict], dict]:
    summaries = []
    metrics = [
        "LandingError_m", "TouchdownVelocity_m_s", "TouchdownTilt_deg",
        "MaxAbsUnwrappedPitch_deg", "PropellantUsed_kg", "FlightTime_s",
        "GimbalSaturation_pct", "ThrustSaturation_pct",
        "MaxAlpha_deg", "MaxAeroForce_N", "MaxAeroMoment_Nm", "Over90Alpha_pct",
    ]
    for ctrl in ("PID", "LQR"):
        grp = [r for r in records if r["Controller"] == ctrl]
        n = len(grp)
        suc = sum(r["Success"] for r in grp)
        lnd = sum(r["Landed"] for r in grp)
        slo, shi = wilson_interval(suc, n)
        row = {
            "Condition": label, "Controller": ctrl, "Runs": n,
            "Touchdowns": lnd, "Successes": suc,
            "SuccessRate_pct": 100.0 * suc / n,
            "SuccessRate_Wilson95_low": 100.0 * slo,
            "SuccessRate_Wilson95_high": 100.0 * shi,
        }
        for m in metrics:
            vals = np.array([r[m] for r in grp if np.isfinite(r[m])], dtype=float)
            if len(vals):
                lo, hi = bootstrap_mean_ci(vals, rng, reps=4000)
                row[f"{m}_mean"] = float(vals.mean())
                row[f"{m}_median"] = float(np.median(vals))
                row[f"{m}_std"] = float(vals.std(ddof=1)) if len(vals) > 1 else 0.0
                row[f"{m}_boot95_low"] = lo
                row[f"{m}_boot95_high"] = hi
            else:
                row[f"{m}_mean"] = row[f"{m}_median"] = row[f"{m}_std"] = float("nan")
                row[f"{m}_boot95_low"] = row[f"{m}_boot95_high"] = float("nan")
        summaries.append(row)

    # Paired bootstrap differences (LQR - PID)
    by_id: Dict[int, Dict[str, dict]] = {}
    for r in records:
        by_id.setdefault(r["Run"], {})[r["Controller"]] = r
    ids = sorted(i for i, p in by_id.items() if "PID" in p and "LQR" in p)
    paired = {"Condition": label, "Pairs": len(ids)}
    d_suc = np.array([int(by_id[i]["LQR"]["Success"]) - int(by_id[i]["PID"]["Success"]) for i in ids], dtype=float)
    lo, hi = bootstrap_mean_ci(100.0 * d_suc, rng, reps=10000)
    paired["SuccessDiff_LQR_minus_PID_pp"] = 100.0 * float(d_suc.mean())
    paired["SuccessDiff_boot95_low_pp"] = lo
    paired["SuccessDiff_boot95_high_pp"] = hi
    for m in ("LandingError_m", "TouchdownVelocity_m_s", "TouchdownTilt_deg", "PropellantUsed_kg", "MaxAbsUnwrappedPitch_deg", "GimbalSaturation_pct"):
        diffs = np.array([
            by_id[i]["LQR"][m] - by_id[i]["PID"][m]
            for i in ids if np.isfinite(by_id[i]["LQR"][m]) and np.isfinite(by_id[i]["PID"][m])
        ], dtype=float)
        if len(diffs) >= 2:
            lo, hi = bootstrap_mean_ci(diffs, rng, reps=10000)
            paired[f"{m}_diff_mean"] = float(diffs.mean())
            paired[f"{m}_diff_boot95_low"] = lo
            paired[f"{m}_diff_boot95_high"] = hi
        else:
            paired[f"{m}_diff_mean"] = paired[f"{m}_diff_boot95_low"] = paired[f"{m}_diff_boot95_high"] = float("nan")
    return summaries, paired


def run_unit_tests(aero: AeroModel) -> dict:
    """Verify aerodynamic sign conventions, interpolation bounds, and dt convergence."""
    checks = []

    # 1. Pure tail-first descent (v_z=-20, w=0, theta=0) -> upward drag (Fa_z > 0), zero horizontal force/moment
    fax, faz, ma, a_deg, vrel, qpa, over90 = aero.forces_and_moment(100.0, 0.0, -20.0, 0.0, 0.0)
    checks.append({
        "test": "tail_first_vertical_drag_sign",
        "passed": faz > 0.0 and abs(fax) < 1e-6 and abs(ma) < 1e-6 and abs(a_deg) < 1e-6 and not over90,
        "detail": f"Fa_x={fax:.3e} N, Fa_z={faz:.3f} N, Ma={ma:.3e} N*m, alpha={a_deg:.3f} deg",
    })

    # 2. Pure rightward crosswind (w_x=+15, v=0, theta=0) -> Fa_x > 0 (pushes right)
    fax, faz, ma, a_deg, vrel, qpa, over90 = aero.forces_and_moment(100.0, 0.0, 0.0, 0.0, 15.0)
    checks.append({
        "test": "crosswind_lateral_force_sign",
        "passed": fax > 0.0 and abs(a_deg - 90.0) < 1e-6,
        "detail": f"Fa_x={fax:.3f} N, Fa_z={faz:.3f} N, Ma={ma:.3f} N*m, alpha={a_deg:.3f} deg",
    })

    # 3. Anti-symmetry: opposite crosswind flips Fa_x and Ma sign
    fax2, faz2, ma2, *_ = aero.forces_and_moment(100.0, 0.0, -20.0, 0.0, -10.0)
    fax1, faz1, ma1, *_ = aero.forces_and_moment(100.0, 0.0, -20.0, 0.0, +10.0)
    checks.append({
        "test": "aero_crosswind_antisymmetry",
        "passed": abs(fax1 + fax2) < 1e-9 and abs(faz1 - faz2) < 1e-9 and abs(ma1 + ma2) < 1e-9,
        "detail": f"sum(Fa_x)={fax1+fax2:.2e}, diff(Fa_z)={faz1-faz2:.2e}, sum(Ma)={ma1+ma2:.2e}",
    })

    # 4. Tail-first CG-shift transfer theorem check: M(x_cg + 0.25) = M(x_cg) - 0.25 * F_N
    _, _, ma_0, *_ = aero.forces_and_moment(100.0, 0.0, -20.0, 0.0, 10.0, cg_shift_m=0.0)
    fax_s, _, ma_s, *_ = aero.forces_and_moment(100.0, 0.0, -20.0, 0.0, 10.0, cg_shift_m=0.25)
    err_cg = abs(ma_s - (ma_0 - 0.25 * fax_s))
    checks.append({
        "test": "cg_shift_moment_transfer",
        "passed": err_cg < 1e-9,
        "detail": f"|M_shifted - (M_0 - 0.25*Fn)|={err_cg:.2e} N*m",
    })

    # 5. dt-convergence check with CFD aero ON under steady crosswind w_x = 8 m/s
    ic = np.array([5.0, CFG.initial_altitude_m, 1.0, CFG.initial_vertical_speed_m_s, math.radians(2.0), 0.0])
    conv_rows = {}
    for dt in (0.02, 0.01, 0.005):
        nsteps = int(round(CFG.max_time_s / dt))
        zr, vzr, azr = build_reference(dt, nsteps)
        kl, _, eig = design_discrete_lqr(dt)
        zeros = np.zeros(nsteps)
        w8 = np.full(nsteps, 8.0)
        for ctrl in ("PID", "LQR"):
            r = simulate(ctrl, 1, ic, zeros, w8, aero, dt_s=dt, z_ref=zr, vz_ref=vzr, az_ref=azr, k_lqr=kl)
            conv_rows.setdefault(ctrl, []).append({
                "dt_s": dt, "err_m": r["LandingError_m"], "vel_m_s": r["TouchdownVelocity_m_s"],
                "tilt_deg": r["TouchdownTilt_deg"], "fuel_kg": r["PropellantUsed_kg"],
                "mass_res_kg": CFG.initial_mass_kg - r["FinalMass_kg"] - r["PropellantUsed_kg"],
            })
    for ctrl, rows in conv_rows.items():
        d_err = abs(rows[1]["err_m"] - rows[2]["err_m"])
        d_vel = abs(rows[1]["vel_m_s"] - rows[2]["vel_m_s"])
        d_tilt = abs(rows[1]["tilt_deg"] - rows[2]["tilt_deg"])
        max_mres = max(abs(x["mass_res_kg"]) for x in rows)
        checks.append({
            "test": f"{ctrl}_cfd_dt_convergence_0.01_vs_0.005",
            "passed": max(d_err, d_vel, d_tilt) < 0.1 and max_mres < 1e-8,
            "detail": f"|dErr|={d_err:.4f} m, |dVel|={d_vel:.4f} m/s, |dTilt|={d_tilt:.4f} deg, max|dm_res|={max_mres:.2e} kg",
        })

    return {"checks": checks, "dt_convergence_cfd": conv_rows, "overall_pass": all(c["passed"] for c in checks)}


def sample_initial_conditions(rng: np.random.Generator, n: int) -> List[np.ndarray]:
    return [
        np.array([
            rng.normal(0.0, CFG.initial_x_std_m),
            CFG.initial_altitude_m,
            rng.normal(0.0, CFG.initial_vx_std_m_s),
            CFG.initial_vertical_speed_m_s,
            rng.normal(0.0, math.radians(CFG.initial_pitch_std_deg)),
            0.0,
        ])
        for _ in range(n)
    ]


def main() -> None:
    t0 = time.time()
    aero = AeroModel(DATA_DIR / "aero_database.csv")
    verif = run_unit_tests(aero)
    (DATA_DIR / "coupled_verification.json").write_text(json.dumps(verif, indent=2), encoding="utf-8")
    print("Verification overall_pass:", verif["overall_pass"])
    for c in verif["checks"]:
        print(f"  [{'PASS' if c['passed'] else 'FAIL'}] {c['test']}: {c['detail']}")

    all_trial_rows: List[dict] = []
    all_summary_rows: List[dict] = []
    all_paired_rows: List[dict] = []
    traj_records: List[dict] = []

    def run_block(label: str, ics, accel_list, wind_list, aero_obj, aero_scale=1.0, cg_shift=0.0, save_run1=False):
        recs = []
        for idx, (ic, ad, wv) in enumerate(zip(ics, accel_list, wind_list), start=1):
            for ctrl in ("PID", "LQR"):
                r = simulate(
                    ctrl, idx, ic, ad, wv, aero_obj,
                    aero_scale=aero_scale, cg_shift_m=cg_shift,
                    record_traj=(save_run1 and idx == 1),
                )
                tr = r.pop("Trajectory")
                r["Condition"] = label
                r["AeroOn"] = aero_obj is not None
                r["AeroScale"] = aero_scale
                r["CGShift_m"] = cg_shift
                recs.append(r)
                if save_run1 and idx == 1 and tr is not None:
                    for row in tr:
                        traj_records.append({
                            "Condition": label, "Controller": ctrl,
                            "Time_s": row[0], "x_m": row[1], "z_m": row[2],
                            "vx_m_s": row[3], "vz_m_s": row[4], "theta_rad": row[5],
                            "omega_rad_s": row[6], "Mass_kg": row[7], "Thrust_N": row[8],
                            "Gimbal_rad": row[9], "WindVx_m_s": row[10], "AccelDist_m_s2": row[11],
                            "Fa_x_N": row[12], "Fa_z_N": row[13], "Ma_Nm": row[14],
                            "Alpha_deg": row[15], "Vrel_m_s": row[16], "q_Pa": row[17],
                        })
        s_rows, p_row = summarize_condition(recs, label, np.random.default_rng(CFG.seed + len(all_paired_rows) * 17 + 1))
        all_trial_rows.extend(recs)
        all_summary_rows.extend(s_rows)
        all_paired_rows.append(p_row)
        print(f"Done {label:32s} | PID {s_rows[0]['Successes']}/{s_rows[0]['Runs']} (err={s_rows[0]['LandingError_m_mean']:.3f}m) | LQR {s_rows[1]['Successes']}/{s_rows[1]['Runs']} (err={s_rows[1]['LandingError_m_mean']:.3f}m)")
        return recs, s_rows, p_row

    # 1. Exact Baseline Draft Reproduction (same seed, same OU sequence generation order!)
    rng_b = np.random.default_rng(CFG.seed)
    ics_b, ad_b, zeros_b = [], [], []
    for _ in range(CFG.trials):
        ics_b.append(np.array([
            rng_b.normal(0.0, CFG.initial_x_std_m), CFG.initial_altitude_m,
            rng_b.normal(0.0, CFG.initial_vx_std_m_s), CFG.initial_vertical_speed_m_s,
            rng_b.normal(0.0, math.radians(CFG.initial_pitch_std_deg)), 0.0,
        ]))
        ad_b.append(make_ou(rng_b, CFG.wind_accel_stationary_std_m_s2, CFG.wind_correlation_time_s))
        zeros_b.append(np.zeros(NSTEPS))
    run_block("exp1_baseline_ou_no_aero", ics_b, ad_b, zeros_b, None, save_run1=True)
    run_block("exp5_baseline_ou_with_aero", ics_b, ad_b, zeros_b, aero, save_run1=True)

    # 2. Calm-Air 2x2 Factorial (zero wind -> isolates self-induced descent aero!)
    rng_c = np.random.default_rng(CFG.seed + 500)
    ics_c = sample_initial_conditions(rng_c, CFG.trials)
    z_list = [np.zeros(NSTEPS) for _ in range(CFG.trials)]
    run_block("exp2_calm_no_aero", ics_c, z_list, z_list, None, save_run1=True)
    run_block("exp2_calm_cfd_aero", ics_c, z_list, z_list, aero, save_run1=True)

    # 3. PRIMARY NEW EXPERIMENT: Physical Atmospheric Crosswind 2x2 Factorial (n=300 pairs)
    rng_w = np.random.default_rng(CFG.seed + 1000)
    ics_w = sample_initial_conditions(rng_w, CFG.trials)
    winds_w = [
        rng_w.normal(0.0, CFG.atm_mean_wind_std_m_s) + make_ou(rng_w, CFG.atm_gust_std_m_s, CFG.atm_gust_tau_s)
        for _ in range(CFG.trials)
    ]
    run_block("exp3_wind_no_aero", ics_w, z_list, winds_w, None, save_run1=True)
    run_block("exp3_wind_cfd_aero", ics_w, z_list, winds_w, aero, save_run1=True)

    # 4. Wind-Speed Sensitivity Sweep (n=100 pairs per level, deterministic mean wind speed * random sign)
    sens_rows = []
    wind_levels = [0.0, 3.0, 6.0, 9.0, 12.0, 15.0, 18.0]
    for vw in wind_levels:
        rng_s = np.random.default_rng(CFG.seed + 2000 + int(vw * 10))
        ics_s = sample_initial_conditions(rng_s, CFG.sensitivity_trials)
        z_s = [np.zeros(NSTEPS) for _ in range(CFG.sensitivity_trials)]
        ws = [
            float(rng_s.choice([-1.0, 1.0])) * vw + make_ou(rng_s, 0.25 * vw, CFG.atm_gust_tau_s)
            for _ in range(CFG.sensitivity_trials)
        ]
        _, s_rows, p_row = run_block(f"exp4_wind_speed_{int(vw):02d}ms", ics_s, z_s, ws, aero, save_run1=(vw == 12.0))
        for sr in s_rows:
            sr["MeanWindSpeed_m_s"] = vw
            sr["GustStd_m_s"] = 0.25 * vw
            sens_rows.append(sr)
    write_csv(DATA_DIR / "wind_speed_sensitivity_cfd.csv", sens_rows)

    # 6. Model-Form Uncertainty (Aero Scale & CG Offset under exp3 wind, n=100 pairs)
    unc_rows = []
    for label, scale, cg_off in [
        ("exp6_aero_0.5x", 0.5, 0.0),
        ("exp6_aero_1.0x", 1.0, 0.0),
        ("exp6_aero_1.5x", 1.5, 0.0),
        ("exp6_cg_minus_0.25m", 1.0, -0.25),
        ("exp6_cg_plus_0.25m", 1.0, +0.25),
    ]:
        _, s_rows, _ = run_block(label, ics_w[:100], z_list[:100], winds_w[:100], aero, aero_scale=scale, cg_shift=cg_off)
        for sr in s_rows:
            sr["AeroScale"] = scale
            sr["CGShift_m"] = cg_shift_val = cg_off
            unc_rows.append(sr)
    write_csv(DATA_DIR / "aero_uncertainty_sensitivity.csv", unc_rows)

    # Save tidy outputs
    write_csv(DATA_DIR / "coupled_trials_all.csv", all_trial_rows)
    write_csv(DATA_DIR / "coupled_summary_all.csv", all_summary_rows)
    write_csv(DATA_DIR / "coupled_paired_comparisons.csv", all_paired_rows)
    write_csv(DATA_DIR / "representative_coupled_trajectories.csv", traj_records)

    manifest = {
        "configuration": asdict(CFG),
        "lqr_hover_spectral_radius": float(np.max(np.abs(LQR_EIG))),
        "elapsed_seconds": time.time() - t0,
        "python": sys.version,
        "platform": platform.platform(),
        "numpy": np.__version__,
        "scipy": __import__("scipy").__version__,
        "pandas": pd.__version__,
        "aero_database": "data/aero_database.csv (OpenFOAM 14 k-omega SST, medium mesh 52,615 cells, alpha=0..90 deg)",
        "note": "All coupled cases preserve baseline controller gains, reference trajectory, and actuator limits identically.",
    }
    (DATA_DIR / "coupled_run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"\nAll coupled experiments finished in {time.time() - t0:.1f} s.")


if __name__ == "__main__":
    main()
