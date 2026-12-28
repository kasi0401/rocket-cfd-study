#!/usr/bin/env python3
"""OpenFOAM 14 (Foundation) case generator for the VTVL rocket CFD study.

Generates a clean, ready-to-run OpenFOAM 14 steady RANS (k-omega SST) case
for external flow around the watertight rocket STL (`rocket_vtvl_body.stl`).

Conventions
-----------
- Rocket body frame: +X = tail -> nose, +Y = pitch axis, +Z = body normal.
- Symmetry plane at y = 0 (half-domain y >= 0; full-body Fx, Fz, My = 2 * half).
- Tail-first descent angle of attack alpha_deg:
    U_inf = (U * cos(alpha), 0, U * sin(alpha))
    alpha = 0 deg  -> pure tail-first axial flow hitting nozzle/base first.
    alpha = 90 deg -> pure lateral crossflow hitting rocket side (+Z direction).
- Moment center (CofR): nominal initial CG at (2.55, 0, 0) m.
- Solver: foamRun -solver incompressibleFluid (steady SIMPLE, kOmegaSST).
- Output sampling: forces (total, pressure, viscous), forceCoeffs, cutPlane (raw).
"""
from __future__ import annotations

import argparse
import math
import shutil
from pathlib import Path


HEADER = """/*--------------------------------*- C++ -*----------------------------------*\\
  =========                 |
  \\\\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\\\    /   O peration     | Website:  https://openfoam.org
    \\\\  /    A nd           | Version:  14
     \\\\/     M anipulation  |
\\*---------------------------------------------------------------------------*/
"""

FOAM_FILE = lambda cls, loc, obj: (
    HEADER
    + "FoamFile\n{\n"
    + f"    format      ascii;\n"
    + f"    class       {cls};\n"
    + f'    location    "{loc}";\n'
    + f"    object      {obj};\n"
    + "}\n"
    + "// * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * //\n\n"
)

MESH_PRESETS = {
    "coarse": dict(blocks=(24, 9, 18),  surf_min=3, surf_max=4, box_level=2, near_level=3, n_layers=3, max_global=400000),
    "medium": dict(blocks=(32, 12, 24), surf_min=4, surf_max=5, box_level=2, near_level=3, n_layers=4, max_global=900000),
    "fine":   dict(blocks=(44, 16, 32), surf_min=4, surf_max=5, box_level=3, near_level=4, n_layers=5, max_global=2000000),
}


def turbulence_ics(u_mag: float, intensity: float = 0.02, length_scale: float = 0.07) -> tuple[float, float, float]:
    """Compute isotropic freestream k, omega, nut for k-omega SST."""
    c_mu = 0.09
    k_val = max(1e-6, 1.5 * (u_mag * intensity) ** 2)
    omega_val = max(1e-4, math.sqrt(k_val) / (c_mu ** 0.25 * length_scale))
    nut_val = k_val / omega_val
    return k_val, omega_val, nut_val


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.replace("\r\n", "\n"), encoding="utf-8", newline="\n")


def generate_case(
    case_dir: Path,
    stl_path: Path,
    mesh_level: str = "medium",
    u_mag: float = 20.0,
    alpha_deg: float = 0.0,
    rho: float = 1.225,
    nu: float = 1.50e-5,
    end_time: int = 500,
    write_interval: int = 250,
    n_procs: int = 8,
    include_cutplane: bool = True,
    with_mesh_only: bool = False,
) -> None:
    p = MESH_PRESETS[mesh_level]
    alpha = math.radians(alpha_deg)
    ux = u_mag * math.cos(alpha)
    uz = u_mag * math.sin(alpha)
    # Drag and lift unit vectors (wind axes) for forceCoeffs sanity check
    drag_dir = (math.cos(alpha), 0.0, math.sin(alpha))
    lift_dir = (-math.sin(alpha), 0.0, math.cos(alpha))
    k_inf, omega_inf, nut_inf = turbulence_ics(u_mag)
    d_ref = 1.0
    s_ref_half = 0.5 * math.pi * (d_ref ** 2) / 4.0  # half-domain symmetry
    cg_x = 2.55

    # Copy STL
    geom_dir = case_dir / "constant" / "geometry"
    geom_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(stl_path, geom_dir / "rocket.stl")

    # ---------------- 0/ fields ----------------
    write_text(
        case_dir / "0" / "U",
        FOAM_FILE("volVectorField", "0", "U")
        + f"dimensions      [velocity];\n\n"
        + f"internalField   uniform ({ux:.6f} 0 {uz:.6f});\n\n"
        + "boundaryField\n{\n"
        + '    #includeEtc "caseDicts/setConstraintTypes"\n\n'
        + "    farfield\n    {\n        type            freestreamVelocity;\n        freestreamValue $internalField;\n    }\n"
        + "    symmetry\n    {\n        type            symmetry;\n    }\n"
        + "    rocket\n    {\n        type            noSlip;\n    }\n"
        + "}\n",
    )

    write_text(
        case_dir / "0" / "p",
        FOAM_FILE("volScalarField", "0", "p")
        + "dimensions      [kinematicPressure];\n\n"
        + "internalField   uniform 0;\n\n"
        + "boundaryField\n{\n"
        + '    #includeEtc "caseDicts/setConstraintTypes"\n\n'
        + "    farfield\n    {\n        type            freestreamPressure;\n        freestreamValue $internalField;\n    }\n"
        + "    symmetry\n    {\n        type            symmetry;\n    }\n"
        + "    rocket\n    {\n        type            zeroGradient;\n    }\n"
        + "}\n",
    )

    write_text(
        case_dir / "0" / "k",
        FOAM_FILE("volScalarField", "0", "k")
        + "dimensions      [turbulentKineticEnergy];\n\n"
        + f"internalField   uniform {k_inf:.6g};\n\n"
        + "boundaryField\n{\n"
        + '    #includeEtc "caseDicts/setConstraintTypes"\n\n'
        + "    farfield\n    {\n        type            freestream;\n        freestreamValue $internalField;\n    }\n"
        + "    symmetry\n    {\n        type            symmetry;\n    }\n"
        + "    rocket\n    {\n        type            kqRWallFunction;\n        value           $internalField;\n    }\n"
        + "}\n",
    )

    write_text(
        case_dir / "0" / "omega",
        FOAM_FILE("volScalarField", "0", "omega")
        + "dimensions      [turbulentOmega];\n\n"
        + f"internalField   uniform {omega_inf:.6g};\n\n"
        + "boundaryField\n{\n"
        + '    #includeEtc "caseDicts/setConstraintTypes"\n\n'
        + "    farfield\n    {\n        type            freestream;\n        freestreamValue $internalField;\n    }\n"
        + "    symmetry\n    {\n        type            symmetry;\n    }\n"
        + "    rocket\n    {\n        type            omegaWallFunction;\n        value           $internalField;\n    }\n"
        + "}\n",
    )

    write_text(
        case_dir / "0" / "nut",
        FOAM_FILE("volScalarField", "0", "nut")
        + "dimensions      [turbulentViscosity];\n\n"
        + f"internalField   uniform {nut_inf:.6g};\n\n"
        + "boundaryField\n{\n"
        + '    #includeEtc "caseDicts/setConstraintTypes"\n\n'
        + "    farfield\n    {\n        type            freestream;\n        freestreamValue $internalField;\n    }\n"
        + "    symmetry\n    {\n        type            symmetry;\n    }\n"
        + "    rocket\n    {\n        type            nutkWallFunction;\n        value           uniform 0;\n    }\n"
        + "}\n",
    )

    # ---------------- constant/ ----------------
    write_text(
        case_dir / "constant" / "physicalProperties",
        FOAM_FILE("dictionary", "constant", "physicalProperties")
        + "viscosityModel  constant;\n\n"
        + f"nu              {nu:.6e};\n",
    )

    write_text(
        case_dir / "constant" / "momentumTransport",
        FOAM_FILE("dictionary", "constant", "momentumTransport")
        + "simulationType  RAS;\n\n"
        + "RAS\n{\n"
        + "    model           kOmegaSST;\n"
        + "    turbulence      on;\n"
        + "}\n",
    )

    # ---------------- system/ ----------------
    nx, ny, nz = p["blocks"]
    write_text(
        case_dir / "system" / "blockMeshDict",
        FOAM_FILE("dictionary", "system", "blockMeshDict")
        + "convertToMeters 1;\n\n"
        + "vertices\n(\n"
        + "    (-18   0 -18)\n"
        + "    ( 30   0 -18)\n"
        + "    ( 30  18 -18)\n"
        + "    (-18  18 -18)\n"
        + "    (-18   0  18)\n"
        + "    ( 30   0  18)\n"
        + "    ( 30  18  18)\n"
        + "    (-18  18  18)\n"
        + ");\n\n"
        + "blocks\n(\n"
        + f"    hex (0 1 2 3 4 5 6 7) ({nx} {ny} {nz}) simpleGrading (1 1 1)\n"
        + ");\n\n"
        + "edges\n(\n);\n\n"
        + "boundary\n(\n"
        + "    symmetry\n    {\n        type symmetry;\n        faces\n        (\n            (0 4 5 1)\n        );\n    }\n"
        + "    farfield\n    {\n        type patch;\n        faces\n        (\n"
        + "            (0 3 7 4)\n"
        + "            (1 5 6 2)\n"
        + "            (3 2 6 7)\n"
        + "            (0 1 2 3)\n"
        + "            (4 7 6 5)\n"
        + "        );\n    }\n"
        + ");\n\n"
        + "mergePatchPairs\n(\n);\n",
    )

    write_text(
        case_dir / "system" / "surfaceFeaturesDict",
        FOAM_FILE("dictionary", "system", "surfaceFeaturesDict")
        + 'surfaces ("rocket.stl");\n\n'
        + "includedAngle   150;\n\n"
        + "subsetFeatures\n{\n"
        + "    nonManifoldEdges    no;\n"
        + "    openEdges           yes;\n"
        + "}\n",
    )

    write_text(
        case_dir / "system" / "meshQualityDict",
        FOAM_FILE("dictionary", "system", "meshQualityDict")
        + '#includeEtc "caseDicts/mesh/generation/meshQualityDict"\n\n'
        + "minFaceWeight   0.02;\n",
    )

    write_text(
        case_dir / "system" / "snappyHexMeshDict",
        FOAM_FILE("dictionary", "system", "snappyHexMeshDict")
        + "castellatedMesh true;\n"
        + "snap            true;\n"
        + "addLayers       true;\n\n"
        + "geometry\n{\n"
        + "    rocket\n    {\n        type triSurface;\n        file \"rocket.stl\";\n    }\n"
        + "    wakeBox\n    {\n        type box;\n        min (-3.0 0.0 -5.0);\n        max (14.0 4.0  8.0);\n    }\n"
        + "    nearBox\n    {\n        type box;\n        min (-1.5 0.0 -2.0);\n        max ( 8.5 2.0  2.5);\n    }\n"
        + "};\n\n"
        + "castellatedMeshControls\n{\n"
        + "    maxLocalCells       200000;\n"
        + f"    maxGlobalCells      {p['max_global']};\n"
        + "    minRefinementCells  10;\n"
        + "    maxLoadUnbalance    0.10;\n"
        + "    nCellsBetweenLevels 3;\n\n"
        + "    features\n    (\n"
        + f"        {{ file \"rocket.eMesh\"; level {p['surf_max']}; }}\n"
        + "    );\n\n"
        + "    refinementSurfaces\n    {\n"
        + "        rocket\n        {\n"
        + f"            level ({p['surf_min']} {p['surf_max']});\n"
        + "            patchInfo\n            {\n                type wall;\n            }\n"
        + "        }\n"
        + "    }\n\n"
        + "    resolveFeatureAngle 30;\n\n"
        + "    refinementRegions\n    {\n"
        + f"        wakeBox {{ mode inside; level {p['box_level']}; }}\n"
        + f"        nearBox {{ mode inside; level {p['near_level']}; }}\n"
        + "    }\n\n"
        + "    insidePoint (-10.31 5.17 5.23);\n"
        + "    allowFreeStandingZoneFaces true;\n"
        + "}\n\n"
        + "snapControls\n{\n"
        + "    nSmoothPatch        3;\n"
        + "    tolerance           2.0;\n"
        + "    nSolveIter          30;\n"
        + "    nRelaxIter          5;\n"
        + "    nFeatureSnapIter    10;\n"
        + "    implicitFeatureSnap false;\n"
        + "    explicitFeatureSnap true;\n"
        + "    multiRegionFeatureSnap false;\n"
        + "}\n\n"
        + "addLayersControls\n{\n"
        + "    relativeSizes       true;\n"
        + "    layers\n    {\n"
        + f"        rocket {{ nSurfaceLayers {p['n_layers']}; }}\n"
        + "    }\n"
        + "    expansionRatio      1.2;\n"
        + "    finalLayerThickness 0.45;\n"
        + "    minThickness        0.10;\n"
        + "    nGrow               0;\n"
        + "    featureAngle        110;\n"
        + "    slipFeatureAngle    30;\n"
        + "    nRelaxIter          5;\n"
        + "    nSmoothSurfaceNormals 1;\n"
        + "    nSmoothNormals      3;\n"
        + "    nSmoothThickness    10;\n"
        + "    maxFaceThicknessRatio 0.5;\n"
        + "    maxThicknessToMedialRatio 0.3;\n"
        + "    minMedianAxisAngle  90;\n"
        + "    nBufferCellsNoExtrude 0;\n"
        + "    nLayerIter          50;\n"
        + "}\n\n"
        + "meshQualityControls\n{\n    #include \"meshQualityDict\"\n}\n\n"
        + "writeFlags ();\n"
        + "mergeTolerance 1e-6;\n",
    )

    write_text(
        case_dir / "system" / "decomposeParDict",
        FOAM_FILE("dictionary", "system", "decomposeParDict")
        + f"numberOfSubdomains {n_procs};\n"
        + "decomposer      hierarchical;\n"
        + "distributor     ptscotch;\n\n"
        + "hierarchical\n{\n"
        + (f"    n               (4 2 1);\n" if n_procs == 8 else f"    n               ({n_procs} 1 1);\n")
        + "    order           xyz;\n"
        + "}\n",
    )

    write_text(
        case_dir / "system" / "fvSchemes",
        FOAM_FILE("dictionary", "system", "fvSchemes")
        + "ddtSchemes\n{\n    default         steadyState;\n}\n\n"
        + "gradSchemes\n{\n    default         Gauss linear;\n    grad(U)         cellLimited Gauss linear 1;\n}\n\n"
        + "divSchemes\n{\n"
        + "    default         none;\n"
        + "    div(phi,U)      bounded Gauss linearUpwindV grad(U);\n"
        + "    div(phi,k)      bounded Gauss upwind;\n"
        + "    div(phi,omega)  bounded Gauss upwind;\n"
        + "    div((nuEff*dev2(T(grad(U))))) Gauss linear;\n"
        + "}\n\n"
        + "laplacianSchemes\n{\n    default         Gauss linear corrected;\n}\n\n"
        + "interpolationSchemes\n{\n    default         linear;\n}\n\n"
        + "snGradSchemes\n{\n    default         corrected;\n}\n\n"
        + "wallDist\n{\n    method meshWave;\n}\n",
    )

    write_text(
        case_dir / "system" / "fvSolution",
        FOAM_FILE("dictionary", "system", "fvSolution")
        + "solvers\n{\n"
        + "    p\n    {\n        solver          GAMG;\n        smoother        GaussSeidel;\n        tolerance       1e-7;\n        relTol          0.01;\n    }\n"
        + "    Phi\n    {\n        $p;\n    }\n"
        + "    U\n    {\n        solver          smoothSolver;\n        smoother        GaussSeidel;\n        tolerance       1e-8;\n        relTol          0.1;\n        nSweeps         1;\n    }\n"
        + "    k\n    {\n        solver          smoothSolver;\n        smoother        GaussSeidel;\n        tolerance       1e-8;\n        relTol          0.1;\n        nSweeps         1;\n    }\n"
        + "    omega\n    {\n        solver          smoothSolver;\n        smoother        GaussSeidel;\n        tolerance       1e-8;\n        relTol          0.1;\n        nSweeps         1;\n    }\n"
        + "}\n\n"
        + "SIMPLE\n{\n    nNonOrthogonalCorrectors 1;\n    consistent      yes;\n}\n\n"
        + "potentialFlow\n{\n    nNonOrthogonalCorrectors 10;\n}\n\n"
        + "relaxationFactors\n{\n    equations\n    {\n        U               0.85;\n        k               0.5;\n        omega           0.5;\n    }\n}\n\n"
        + "cache\n{\n    grad(U);\n}\n",
    )

    # Functions: forces (body axes, raw pressure+viscous) + forceCoeffs (wind axes) + optional cutPlane
    functions_text = (
        FOAM_FILE("dictionary", "system", "functions")
        + "forcesBody\n{\n"
        + "    type            forces;\n"
        + '    libs            ("libforces.so");\n'
        + "    writeControl    timeStep;\n"
        + "    writeInterval   1;\n"
        + "    log             no;\n"
        + "    patches         (rocket);\n"
        + "    rho             rhoInf;\n"
        + f"    rhoInf          {rho:.6f};\n"
        + f"    CofR            ({cg_x:.6f} 0 0);\n"
        + "}\n\n"
        + "forceCoeffsWind\n{\n"
        + "    type            forceCoeffs;\n"
        + '    libs            ("libforces.so");\n'
        + "    writeControl    timeStep;\n"
        + "    writeInterval   1;\n"
        + "    log             no;\n"
        + "    patches         (rocket);\n"
        + "    rho             rhoInf;\n"
        + f"    rhoInf          {rho:.6f};\n"
        + f"    liftDir         ({lift_dir[0]:.8f} {lift_dir[1]:.8f} {lift_dir[2]:.8f});\n"
        + f"    dragDir         ({drag_dir[0]:.8f} {drag_dir[1]:.8f} {drag_dir[2]:.8f});\n"
        + f"    CofR            ({cg_x:.6f} 0 0);\n"
        + "    pitchAxis       (0 1 0);\n"
        + f"    magUInf         {u_mag:.6f};\n"
        + f"    lRef            {d_ref:.6f};\n"
        + f"    Aref            {s_ref_half:.8f};\n"
        + "}\n"
    )
    if include_cutplane:
        functions_text += (
            "\ncutPlaneSym\n{\n"
            + "    type            surfaces;\n"
            + '    libs            ("libsampling.so");\n'
            + "    writeControl    writeTime;\n"
            + "    surfaceFormat   raw;\n"
            + "    fields          (p U);\n"
            + "    interpolationScheme cellPoint;\n"
            + "    surfaces\n    {\n"
            + "        ySlice\n        {\n"
            + "            type            cutPlane;\n"
            + "            point           (0 0.015 0);\n"
            + "            normal          (0 1 0);\n"
            + "            interpolate     true;\n"
            + "        }\n"
            + "    }\n"
            + "}\n"
        )
    functions_text += (
        "\nyPlusRocket\n{\n"
        + "    type            yPlus;\n"
        + '    libs            ("libfieldFunctionObjects.so");\n'
        + "    writeControl    writeTime;\n"
        + "    log             yes;\n"
        + "}\n"
    )
    write_text(case_dir / "system" / "functions", functions_text)

    write_text(
        case_dir / "system" / "controlDict",
        FOAM_FILE("dictionary", "system", "controlDict")
        + "solver          incompressibleFluid;\n\n"
        + "startFrom       startTime;\n"
        + "startTime       0;\n"
        + "stopAt          endTime;\n"
        + f"endTime         {end_time};\n"
        + "deltaT          1;\n"
        + "writeControl    timeStep;\n"
        + f"writeInterval   {write_interval};\n"
        + "purgeWrite      2;\n"
        + "writeFormat     ascii;\n"
        + "writePrecision  6;\n"
        + "writeCompression off;\n"
        + "timeFormat      general;\n"
        + "timePrecision   6;\n"
        + "runTimeModifiable true;\n",
    )

    if not with_mesh_only:
        allrun = (
            "#!/bin/sh\n"
            "cd \"${0%/*}\" || exit 1\n"
            ". /opt/openfoam14/etc/bashrc\n"
            ". \"$WM_PROJECT_DIR/bin/tools/RunFunctions\"\n\n"
            "runApplication surfaceFeatures\n"
            "runApplication blockMesh\n"
            "runApplication decomposePar -copyZero\n"
            "runParallel snappyHexMesh\n"
            "runApplication reconstructPar -constant\n"
            "rm -rf processor*\n"
            "runApplication checkMesh\n"
            "runApplication decomposePar -copyZero\n"
            "runParallel potentialFoam\n"
            "runParallel foamRun\n"
            "runApplication reconstructPar -latestTime\n"
        )
        allrun_path = case_dir / "Allrun"
        write_text(allrun_path, allrun)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case-dir", type=Path, required=True)
    ap.add_argument("--stl", type=Path, default=Path(__file__).resolve().parent / "geometry" / "rocket_vtvl_body.stl")
    ap.add_argument("--mesh", choices=list(MESH_PRESETS.keys()), default="medium")
    ap.add_argument("--U", type=float, default=20.0)
    ap.add_argument("--alpha", type=float, default=0.0)
    ap.add_argument("--rho", type=float, default=1.225)
    ap.add_argument("--nu", type=float, default=1.50e-5)
    ap.add_argument("--end-time", type=int, default=500)
    ap.add_argument("--write-interval", type=int, default=250)
    ap.add_argument("--n-procs", type=int, default=8)
    ap.add_argument("--no-cutplane", action="store_true")
    args = ap.parse_args()
    generate_case(
        case_dir=args.case_dir,
        stl_path=args.stl,
        mesh_level=args.mesh,
        u_mag=args.U,
        alpha_deg=args.alpha,
        rho=args.rho,
        nu=args.nu,
        end_time=args.end_time,
        write_interval=args.write_interval,
        n_procs=args.n_procs,
        include_cutplane=not args.no_cutplane,
    )
    print(f"Generated OpenFOAM 14 case: {args.case_dir}")


if __name__ == "__main__":
    main()
