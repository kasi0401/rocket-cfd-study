#!/usr/bin/env python3
"""Generate watertight parametric STL geometry for the representative VTVL rocket.

Geometry Specification
----------------------
Generic, non-proprietary axisymmetric reusable vertical-landing rocket body
sized to be consistent with the baseline planar landing study:
  - Total length:        L = 6.00 m
  - Fuselage diameter:   D = 1.00 m (fineness ratio L/D = 6.0)
  - Reference area:      S_ref = pi * D^2 / 4 = 0.785398 m^2
  - Reference length:    L_ref = D = 1.00 m
  - Gimbal pivot plane:  x_g = 0.55 m from nozzle exit plane
  - Nominal initial CG:  x_CG = 2.55 m (gimbal arm l_g = 2.00 m, matching baseline)
  - Initial mass/inertia: m0 = 2000 kg, I_yy0 = 2500 kg*m^2

Two STL orientations are exported (meters, binary STL, outward normals):
  1. rocket_vtvl_body.stl      : +X tail->nose (OpenFOAM body-frame convention)
  2. rocket_vtvl_body_z_up.stl : +Z tail->nose (standard CAD/viewer upright)

Also writes rocket_geometry_spec.json and an interactive 3-D preview HTML.
"""
from __future__ import annotations

import json
import math
import struct
from collections import Counter
from pathlib import Path
from typing import List, Tuple

import numpy as np
import plotly.graph_objects as go


OUT_DIR = Path(__file__).resolve().parent / "geometry"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def build_rocket_profile() -> np.ndarray:
    """Return ordered (x, r) meridional profile from tail cap to nose cap.

    Profile starts strictly at r=0 (x=0.00 m) and ends strictly at r=0 (x=6.00 m),
    with no duplicate consecutive points so the revolved surface is manifold.
    """
    pts: List[Tuple[float, float]] = []

    def add_pts(xs: np.ndarray, rs: np.ndarray) -> None:
        for x, r in zip(xs, rs):
            if pts and math.hypot(x - pts[-1][0], r - pts[-1][1]) < 1e-7:
                continue
            pts.append((float(x), float(r)))

    # 1. Flat closed nozzle exit cap (plume-off boundary) with small chamfered lip
    add_pts(np.linspace(0.0, 0.27, 8, endpoint=False) * 0.0, np.linspace(0.0, 0.27, 8, endpoint=False))
    # Rounded nozzle exit lip (radius 0.02 m)
    phi_lip = np.linspace(-math.pi / 2.0, 0.0, 7)
    add_pts(0.02 + 0.02 * np.sin(phi_lip), 0.27 + 0.02 * np.cos(phi_lip))

    # 2. External parabolic bell nozzle narrowing toward throat collar (x = 0.02 -> 0.42)
    t_noz = np.linspace(0.0, 1.0, 20)
    x_noz = 0.02 + 0.40 * t_noz
    # Smooth convex-ish external bell contour from r=0.29 down to r=0.17 at throat
    r_noz = 0.17 + (0.29 - 0.17) * (1.0 - t_noz) ** 1.35
    add_pts(x_noz, r_noz)

    # 3. Aft engine bay collar transition (x = 0.42 -> 0.55, r = 0.17 -> 0.38)
    t_col = np.linspace(0.0, 1.0, 12)
    s_col = 0.5 * (1.0 - np.cos(math.pi * t_col))
    add_pts(0.42 + 0.13 * t_col, 0.17 + (0.38 - 0.17) * s_col)

    # 4. Smooth boattail / thrust-structure fairing (x = 0.55 -> 1.05, r = 0.38 -> 0.50)
    t_bt = np.linspace(0.0, 1.0, 18)
    s_bt = 0.5 * (1.0 - np.cos(math.pi * t_bt))
    add_pts(0.55 + 0.50 * t_bt, 0.38 + (0.50 - 0.38) * s_bt)

    # 5. Main cylindrical fuselage / propellant tank (x = 1.05 -> 4.60, r = 0.50)
    add_pts(np.linspace(1.05, 4.60, 40), np.full(40, 0.50))

    # 6. Tangent ogive nose cone (x = 4.60 -> 5.975, smoothly meeting r=0.50 with dr/dx=0)
    L_ogive = 1.40
    R_base = 0.50
    rho_ogive = (R_base ** 2 + L_ogive ** 2) / (2.0 * R_base)
    # Match hemispherical tip cap of radius r_tip tangent to the ogive
    x_tip_end = 6.00
    r_tip = 0.03
    # Find tangent station along ogive where radius approaches r_tip
    # Exact nose station where ogive meets a smooth nose cap:
    s_nose = np.linspace(0.0, 1.365, 36)
    x_og = 4.60 + s_nose
    r_og = np.sqrt(np.maximum(0.0, rho_ogive ** 2 - s_nose ** 2)) + R_base - rho_ogive
    add_pts(x_og, r_og)

    # 7. Smooth blunt nose cap closing at x=6.00, r=0.00
    x_join, r_join = pts[-1]
    dx_cap = x_tip_end - x_join
    # Tangent slope at join from ogive
    t_cap = np.linspace(0.0, 1.0, 10)[1:]
    # Ellipsoidal quarter-cap closure (exact r=0 at x=6.00)
    x_cap = x_join + dx_cap * np.sin(0.5 * math.pi * t_cap)
    r_cap = r_join * np.cos(0.5 * math.pi * t_cap)
    r_cap[-1] = 0.0
    add_pts(x_cap, r_cap)

    return np.asarray(pts, dtype=np.float64)


def revolve_profile(profile: np.ndarray, n_theta: int = 96) -> Tuple[np.ndarray, np.ndarray]:
    """Revolve (x, r) profile around the +X axis into a watertight indexed triangle mesh.

    Returns (vertices [V, 3], faces [F, 3]) with outward-pointing normals.
    """
    n_p = len(profile)
    if profile[0, 1] != 0.0 or profile[-1, 1] != 0.0:
        raise ValueError("Profile must start and end at r = 0 for a closed solid.")

    thetas = np.linspace(0.0, 2.0 * math.pi, n_theta, endpoint=False)
    cos_t = np.cos(thetas)
    sin_t = np.sin(thetas)

    verts: List[Tuple[float, float, float]] = []
    ring_idx: List[List[int]] = []

    for i in range(n_p):
        x, r = profile[i]
        if i == 0 or i == n_p - 1 or r < 1e-12:
            idx = len(verts)
            verts.append((float(x), 0.0, 0.0))
            ring_idx.append([idx])
        else:
            start = len(verts)
            for ct, st in zip(cos_t, sin_t):
                verts.append((float(x), float(r * ct), float(r * st)))
            ring_idx.append(list(range(start, start + n_theta)))

    faces: List[Tuple[int, int, int]] = []
    for i in range(n_p - 1):
        r0 = ring_idx[i]
        r1 = ring_idx[i + 1]
        if len(r0) == 1 and len(r1) == n_theta:
            # Tail cap fan: profile moves outward (+r) at x=0, outward normal must point -X
            c = r0[0]
            for j in range(n_theta):
                jn = (j + 1) % n_theta
                faces.append((c, r1[j], r1[jn]))
        elif len(r0) == n_theta and len(r1) == 1:
            # Nose cap fan: profile moves inward (-r) at x=L, outward normal must point +X
            c = r1[0]
            for j in range(n_theta):
                jn = (j + 1) % n_theta
                faces.append((r0[j], c, r0[jn]))
        elif len(r0) == n_theta and len(r1) == n_theta:
            # Quad strip split into two triangles (normal outward from X axis)
            for j in range(n_theta):
                jn = (j + 1) % n_theta
                faces.append((r0[j], r1[j], r1[jn]))
                faces.append((r0[j], r1[jn], r0[jn]))
        else:
            raise RuntimeError(f"Unsupported ring pair lengths: {len(r0)}, {len(r1)}")

    v_arr = np.asarray(verts, dtype=np.float64)
    f_arr = np.asarray(faces, dtype=np.int64)

    # Check signed volume and flip winding if negative so normals are strictly outward
    vol = signed_volume(v_arr, f_arr)
    if vol < 0.0:
        f_arr = f_arr[:, [0, 2, 1]]
    return v_arr, f_arr


def signed_volume(verts: np.ndarray, faces: np.ndarray) -> float:
    v0 = verts[faces[:, 0]]
    v1 = verts[faces[:, 1]]
    v2 = verts[faces[:, 2]]
    return float(np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2))) / 6.0)


def surface_area(verts: np.ndarray, faces: np.ndarray) -> float:
    v0 = verts[faces[:, 0]]
    v1 = verts[faces[:, 1]]
    v2 = verts[faces[:, 2]]
    return float(0.5 * np.sum(np.linalg.norm(np.cross(v1 - v0, v2 - v0), axis=1)))


def volume_centroid(verts: np.ndarray, faces: np.ndarray) -> np.ndarray:
    v0 = verts[faces[:, 0]]
    v1 = verts[faces[:, 1]]
    v2 = verts[faces[:, 2]]
    cross = np.cross(v1, v2)
    tet_vol = np.einsum("ij,ij->i", v0, cross) / 6.0
    total_vol = np.sum(tet_vol)
    tet_cent = (v0 + v1 + v2) / 4.0
    return np.sum(tet_cent * tet_vol[:, None], axis=0) / total_vol


def check_watertight(faces: np.ndarray) -> Tuple[bool, int, int]:
    directed = Counter()
    for a, b, c in faces:
        for u, v in ((int(a), int(b)), (int(b), int(c)), (int(c), int(a))):
            directed[(u, v)] += 1
    non_manifold = sum(1 for cnt in directed.values() if cnt != 1)
    unmatched = sum(1 for (u, v), cnt in directed.items() if directed.get((v, u), 0) != cnt)
    return (non_manifold == 0 and unmatched == 0), non_manifold, unmatched


def write_binary_stl(path: Path, verts: np.ndarray, faces: np.ndarray, header_text: str) -> None:
    header = header_text.encode("ascii", errors="replace")[:80].ljust(80, b" ")
    v0 = verts[faces[:, 0]]
    v1 = verts[faces[:, 1]]
    v2 = verts[faces[:, 2]]
    normals = np.cross(v1 - v0, v2 - v0)
    lens = np.linalg.norm(normals, axis=1, keepdims=True)
    lens[lens == 0.0] = 1.0
    normals = normals / lens

    with path.open("wb") as f:
        f.write(header)
        f.write(struct.pack("<I", len(faces)))
        for i in range(len(faces)):
            f.write(
                struct.pack(
                    "<12fH",
                    normals[i, 0], normals[i, 1], normals[i, 2],
                    v0[i, 0], v0[i, 1], v0[i, 2],
                    v1[i, 0], v1[i, 1], v1[i, 2],
                    v2[i, 0], v2[i, 1], v2[i, 2],
                    0,
                )
            )


def rotate_x_to_z_up(verts: np.ndarray) -> np.ndarray:
    """Map OpenFOAM body frame (+X axis, +Y pitch, +Z normal) -> CAD upright (+Z up)."""
    out = np.empty_like(verts)
    out[:, 0] = verts[:, 2]   # CAD X = body normal Z
    out[:, 1] = verts[:, 1]   # CAD Y = body pitch Y
    out[:, 2] = verts[:, 0]   # CAD Z = body axial X
    return out


def save_preview_html(profile: np.ndarray, verts_z: np.ndarray, faces: np.ndarray) -> None:
    from plotly.subplots import make_subplots

    fig = make_subplots(
        rows=1, cols=2,
        specs=[[{"type": "xy"}, {"type": "scene"}]],
        column_widths=[0.42, 0.58],
        subplot_titles=("Meridional Profile & Key Stations", "3-D Watertight STL Preview (Z-up)"),
    )
    # 2D profile (mirrored)
    fig.add_trace(
        go.Scatter(
            x=np.concatenate([profile[:, 1], -profile[::-1, 1]]),
            y=np.concatenate([profile[:, 0], profile[::-1, 0]]),
            fill="toself",
            fillcolor="rgba(31, 90, 148, 0.18)",
            line=dict(color="#1f5a94", width=2.2),
            name="Outer Mold Line",
        ),
        row=1, col=1,
    )
    # Reference stations
    for label, x_pos, color in [
        ("Gimbal Pivot (0.55 m)", 0.55, "#d1495b"),
        ("Nominal CG (2.55 m)", 2.55, "#2b9348"),
        ("Tank/Nose Join (4.60 m)", 4.60, "#6c757d"),
    ]:
        fig.add_trace(
            go.Scatter(
                x=[-0.72, 0.72], y=[x_pos, x_pos],
                mode="lines",
                line=dict(color=color, dash="dash", width=1.6),
                name=label,
            ),
            row=1, col=1,
        )
    fig.add_trace(
        go.Scatter(
            x=[0], y=[2.55], mode="markers+text",
            marker=dict(size=10, color="#2b9348", symbol="circle-cross"),
            text=["  CG (x=2.55 m)"], textposition="middle right",
            showlegend=False,
        ),
        row=1, col=1,
    )
    fig.update_xaxes(title_text="Radial distance (m)", scaleanchor="y", scaleratio=1, row=1, col=1)
    fig.update_yaxes(title_text="Axial station from nozzle exit (m)", range=[-0.3, 6.3], row=1, col=1)

    # 3D Mesh
    fig.add_trace(
        go.Mesh3d(
            x=verts_z[:, 0], y=verts_z[:, 1], z=verts_z[:, 2],
            i=faces[:, 0], j=faces[:, 1], k=faces[:, 2],
            color="#3b6f9f", opacity=0.95,
            lighting=dict(ambient=0.45, diffuse=0.8, specular=0.35, roughness=0.45),
            name="STL Surface",
            showscale=False,
        ),
        row=1, col=2,
    )
    fig.update_layout(
        title="Representative Reusable VTVL Rocket Geometry (L = 6.0 m, D = 1.0 m, Finless Plume-Off)",
        template="plotly_white",
        height=680,
        width=1180,
        scene=dict(
            xaxis_title="X (m)", yaxis_title="Y (m)", zaxis_title="Z (m)",
            aspectmode="data",
            camera=dict(eye=dict(x=1.5, y=-1.8, z=0.8)),
        ),
        legend=dict(orientation="h", yanchor="bottom", y=-0.12, xanchor="center", x=0.5),
    )
    fig.write_html(str(OUT_DIR / "rocket_geometry_preview.html"), include_plotlyjs="cdn")


def main() -> None:
    profile = build_rocket_profile()
    verts, faces = revolve_profile(profile, n_theta=96)

    # Check outward winding and watertightness
    is_wt, non_man, unmatched = check_watertight(faces)
    vol = signed_volume(verts, faces)
    area = surface_area(verts, faces)
    centroid = volume_centroid(verts, faces)
    bbox_min = verts.min(axis=0)
    bbox_max = verts.max(axis=0)

    if not is_wt or vol <= 0.0:
        raise RuntimeError(f"Geometry check failed: watertight={is_wt}, non_manifold={non_man}, unmatched={unmatched}, vol={vol}")

    stl_openfoam = OUT_DIR / "rocket_vtvl_body.stl"
    write_binary_stl(stl_openfoam, verts, faces, "Representative VTVL Rocket L=6m D=1m (+X tail->nose) OpenFOAM")

    verts_z = rotate_x_to_z_up(verts)
    faces_z = faces.copy()
    if signed_volume(verts_z, faces_z) < 0.0:
        faces_z = faces_z[:, [0, 2, 1]]
    stl_zup = OUT_DIR / "rocket_vtvl_body_z_up.stl"
    write_binary_stl(stl_zup, verts_z, faces_z, "Representative VTVL Rocket L=6m D=1m (+Z up) CAD/Viewer")

    spec = {
        "name": "Representative Reusable VTVL Rocket Body (Finless, Plume-Off)",
        "disclaimer": "Generic representative research geometry; not a real proprietary launch vehicle.",
        "total_length_m": float(bbox_max[0] - bbox_min[0]),
        "max_diameter_m": float(bbox_max[2] - bbox_min[2]),
        "fineness_ratio_L_over_D": float((bbox_max[0] - bbox_min[0]) / (bbox_max[2] - bbox_min[2])),
        "S_ref_m2": float(math.pi * 1.0 ** 2 / 4.0),
        "L_ref_m": 1.0,
        "gimbal_pivot_x_m": 0.55,
        "nominal_cg_x_m": 2.55,
        "gimbal_arm_lg_m": 2.00,
        "baseline_initial_mass_kg": 2000.0,
        "baseline_initial_Iyy_kg_m2": 2500.0,
        "sections": {
            "nozzle_exit_cap_m": [0.00, 0.02],
            "bell_nozzle_m": [0.02, 0.42],
            "aft_collar_m": [0.42, 0.55],
            "boattail_fairing_m": [0.55, 1.05],
            "cylindrical_fuselage_m": [1.05, 4.60],
            "tangent_ogive_nose_m": [4.60, 5.965],
            "nose_tip_cap_m": [5.965, 6.00],
        },
        "mesh_verification": {
            "vertices": int(len(verts)),
            "triangles": int(len(faces)),
            "watertight": bool(is_wt),
            "non_manifold_edges": int(non_man),
            "unmatched_edges": int(unmatched),
            "enclosed_volume_m3": float(vol),
            "wetted_surface_area_m2": float(area),
            "geometric_centroid_m": [float(c) for c in centroid],
            "bbox_min_m": [float(v) for v in bbox_min],
            "bbox_max_m": [float(v) for v in bbox_max],
        },
        "files": {
            "openfoam_stl_x_axial": str(stl_openfoam.name),
            "cad_stl_z_up": str(stl_zup.name),
        },
    }
    (OUT_DIR / "rocket_geometry_spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
    save_preview_html(profile, verts_z, faces_z)

    print("STL generation complete:")
    print(json.dumps(spec["mesh_verification"], indent=2))
    print(f"Wrote: {stl_openfoam} ({stl_openfoam.stat().st_size:,} bytes)")
    print(f"Wrote: {stl_zup} ({stl_zup.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
