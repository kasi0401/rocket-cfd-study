#!/usr/bin/env python3
"""Build a full 3-D transient (PIMPLE) OpenFOAM 14 vortex-shedding case.

Rocket orientation: +X tail->nose (x = 0..6 m, D = 1.0 m), crosswind along +Z (U = 20 m/s).
Domain is FULL 3-D (no symmetry wall at y=0!) so alternating Karman vortices can
oscillate freely across +-Y behind the cylindrical rocket body.

Outputs:
  - Full 3-D time folders every write_interval s (for live playback in ParaView!)
  - Synchronized raw cutPlane slices:
      * xSlice (x = 2.80 m, YZ cross-section showing Karman vortex street)
      * ySlice (y = 0.00 m, XZ rocket side-profile showing pressure & wake)
  - Oscillating forces & moments (`forcesBody/0/forces.dat`) at every write step.
"""
from __future__ import annotations

import math
import shutil
from pathlib import Path

ROOT = Path(r"C:\Users\susha\OneDrive\Desktop\rocket_cfd_study")
STL = ROOT / "geometry" / "rocket_vtvl_body.stl"
CASE = ROOT / "openfoam_runs" / "transient_vortex_90_v2"

HEADER = """/*--------------------------------*- C++ -*----------------------------------*\\
  =========                 |
  \\\\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\\\    /   O peration     | Website:  https://openfoam.org
    \\\\  /    A nd           | Version:  14
     \\\\/     M anipulation  |
\\*---------------------------------------------------------------------------*/
"""

def foam_hdr(cls: str, loc: str, obj: str) -> str:
    return (
        HEADER
        + "FoamFile\n{\n"
        + "    format      ascii;\n"
        + f"    class       {cls};\n"
        + f'    location    "{loc}";\n'
        + f"    object      {obj};\n"
        + "}\n"
        + "// * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * //\n\n"
    )

def w(path: Path, txt: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(txt.replace("\r\n", "\n"), encoding="utf-8", newline="\n")


def main() -> None:
    if CASE.exists():
        shutil.rmtree(CASE)
    (CASE / "constant" / "geometry").mkdir(parents=True, exist_ok=True)
    shutil.copy2(STL, CASE / "constant" / "geometry" / "rocket.stl")

    u_mag = 20.0
    rho = 1.225
    nu = 1.50e-5
    # Turbulence I = 2%, length scale = 0.07 D
    k_inf = 1.5 * (u_mag * 0.02) ** 2
    omega_inf = math.sqrt(k_inf) / (0.09 ** 0.25 * 0.07)
    nut_inf = k_inf / omega_inf

    # ---------------- 0/ fields ----------------
    # Farfield is strictly (0, 0, 20). Small initial Y velocity seed (0.8 m/s) in internalField
    # breaks exact symmetry so natural alternating Karman vortex shedding triggers promptly.
    w(CASE / "0" / "U", foam_hdr("volVectorField", "0", "U")
      + "dimensions      [velocity];\n\n"
      + "internalField   uniform (0 0.8 20);\n\n"
      + "boundaryField\n{\n"
      + '    #includeEtc "caseDicts/setConstraintTypes"\n\n'
      + "    farfield\n    {\n        type            freestreamVelocity;\n        freestreamValue uniform (0 0 20);\n    }\n"
      + "    rocket\n    {\n        type            noSlip;\n    }\n}\n")

    w(CASE / "0" / "p", foam_hdr("volScalarField", "0", "p")
      + "dimensions      [kinematicPressure];\n\n"
      + "internalField   uniform 0;\n\n"
      + "boundaryField\n{\n"
      + '    #includeEtc "caseDicts/setConstraintTypes"\n\n'
      + "    farfield\n    {\n        type            freestreamPressure;\n        freestreamValue uniform 0;\n    }\n"
      + "    rocket\n    {\n        type            zeroGradient;\n    }\n}\n")

    w(CASE / "0" / "k", foam_hdr("volScalarField", "0", "k")
      + "dimensions      [turbulentKineticEnergy];\n\n"
      + f"internalField   uniform {k_inf:.6g};\n\n"
      + "boundaryField\n{\n"
      + '    #includeEtc "caseDicts/setConstraintTypes"\n\n'
      + "    farfield\n    {\n        type            freestream;\n        freestreamValue $internalField;\n    }\n"
      + "    rocket\n    {\n        type            kqRWallFunction;\n        value           $internalField;\n    }\n}\n")

    w(CASE / "0" / "omega", foam_hdr("volScalarField", "0", "omega")
      + "dimensions      [turbulentOmega];\n\n"
      + f"internalField   uniform {omega_inf:.6g};\n\n"
      + "boundaryField\n{\n"
      + '    #includeEtc "caseDicts/setConstraintTypes"\n\n'
      + "    farfield\n    {\n        type            freestream;\n        freestreamValue $internalField;\n    }\n"
      + "    rocket\n    {\n        type            omegaWallFunction;\n        value           $internalField;\n    }\n}\n")

    w(CASE / "0" / "nut", foam_hdr("volScalarField", "0", "nut")
      + "dimensions      [turbulentViscosity];\n\n"
      + f"internalField   uniform {nut_inf:.6g};\n\n"
      + "boundaryField\n{\n"
      + '    #includeEtc "caseDicts/setConstraintTypes"\n\n'
      + "    farfield\n    {\n        type            freestream;\n        freestreamValue $internalField;\n    }\n"
      + "    rocket\n    {\n        type            nutkWallFunction;\n        value           uniform 0;\n    }\n}\n")

    # ---------------- constant/ ----------------
    w(CASE / "constant" / "physicalProperties", foam_hdr("dictionary", "constant", "physicalProperties")
      + "viscosityModel  constant;\n\n"
      + f"nu              {nu:.6e};\n")

    # Note: Use LES kOmegaSSTDDES? First check pure URANS kOmegaSST (fast & smooth!) — actually
    # kOmegaSST works reliably with wall functions and crisp alternating wake in 3-D crossflow.
    w(CASE / "constant" / "momentumTransport", foam_hdr("dictionary", "constant", "momentumTransport")
      + "simulationType  RAS;\n\n"
      + "RAS\n{\n    model           kOmegaSST;\n    turbulence      on;\n}\n")

    # ---------------- system/ ----------------
    w(CASE / "system" / "blockMeshDict", foam_hdr("dictionary", "system", "blockMeshDict")
      + "convertToMeters 1;\n\n"
      + "vertices\n(\n"
      + "    (-6  -10  -6)\n"
      + "    (12  -10  -6)\n"
      + "    (12   10  -6)\n"
      + "    (-6   10  -6)\n"
      + "    (-6  -10  16)\n"
      + "    (12  -10  16)\n"
      + "    (12   10  16)\n"
      + "    (-6   10  16)\n"
      + ");\n\n"
      + "blocks\n(\n"
      + "    hex (0 1 2 3 4 5 6 7) (18 20 22) simpleGrading (1 1 1)\n"
      + ");\n\n"
      + "edges ();\n\n"
      + "boundary\n(\n"
      + "    farfield\n    {\n        type patch;\n        faces\n        (\n"
      + "            (0 3 7 4)\n            (1 5 6 2)\n            (0 4 5 1)\n"
      + "            (3 2 6 7)\n            (0 1 2 3)\n            (4 7 6 5)\n"
      + "        );\n    }\n"
      + ");\n\nmergePatchPairs ();\n")

    w(CASE / "system" / "surfaceFeaturesDict", foam_hdr("dictionary", "system", "surfaceFeaturesDict")
      + 'surfaces ("rocket.stl");\n\nincludedAngle   150;\n\nsubsetFeatures\n{\n'
      + "    nonManifoldEdges    no;\n    openEdges           yes;\n}\n")

    w(CASE / "system" / "meshQualityDict", foam_hdr("dictionary", "system", "meshQualityDict")
      + '#includeEtc "caseDicts/mesh/generation/meshQualityDict"\n\nminFaceWeight   0.02;\n')

    w(CASE / "system" / "snappyHexMeshDict", foam_hdr("dictionary", "system", "snappyHexMeshDict")
      + "castellatedMesh true;\nsnap            true;\naddLayers       true;\n\n"
      + "geometry\n{\n"
      + '    rocket { type triSurface; file "rocket.stl"; }\n'
      + "    wakeBox { type box; min (-1.2 -2.6 -1.5); max (7.4 2.6 11.0); }\n"
      + "    nearBox { type box; min (-0.6 -1.5 -1.1); max (6.6 1.5 3.8); }\n"
      + "};\n\n"
      + "castellatedMeshControls\n{\n"
      + "    maxLocalCells       200000;\n"
      + "    maxGlobalCells      1200000;\n"
      + "    minRefinementCells  10;\n"
      + "    maxLoadUnbalance    0.10;\n"
      + "    nCellsBetweenLevels 2;\n\n"
      + '    features ( { file "rocket.eMesh"; level 4; } );\n\n'
      + "    refinementSurfaces\n    {\n"
      + "        rocket { level (3 4); patchInfo { type wall; } }\n"
      + "    }\n\n"
      + "    resolveFeatureAngle 30;\n\n"
      + "    refinementRegions\n    {\n"
      + "        wakeBox { mode inside; level 2; }\n"
      + "        nearBox { mode inside; level 3; }\n"
      + "    }\n\n"
      + "    insidePoint (-4.31 5.17 5.23);\n"
      + "    allowFreeStandingZoneFaces true;\n"
      + "}\n\n"
      + "snapControls\n{\n"
      + "    nSmoothPatch 3;\n    tolerance 2.0;\n    nSolveIter 30;\n"
      + "    nRelaxIter 5;\n    nFeatureSnapIter 10;\n"
      + "    implicitFeatureSnap false;\n    explicitFeatureSnap true;\n    multiRegionFeatureSnap false;\n"
      + "}\n\n"
      + "addLayersControls\n{\n"
      + "    relativeSizes true;\n"
      + "    layers { rocket { nSurfaceLayers 3; } }\n"
      + "    expansionRatio 1.2;\n    finalLayerThickness 0.45;\n    minThickness 0.10;\n"
      + "    nGrow 0;\n    featureAngle 110;\n    slipFeatureAngle 30;\n"
      + "    nRelaxIter 5;\n    nSmoothSurfaceNormals 1;\n    nSmoothNormals 3;\n"
      + "    nSmoothThickness 10;\n    maxFaceThicknessRatio 0.5;\n"
      + "    maxThicknessToMedialRatio 0.3;\n    minMedianAxisAngle 90;\n"
      + "    nBufferCellsNoExtrude 0;\n    nLayerIter 50;\n"
      + "}\n\n"
      + 'meshQualityControls { #include "meshQualityDict" }\n\n'
      + "writeFlags ();\nmergeTolerance 1e-6;\n")

    w(CASE / "system" / "decomposeParDict", foam_hdr("dictionary", "system", "decomposeParDict")
      + "numberOfSubdomains 8;\n"
      + "decomposer      hierarchical;\n"
      + "distributor     ptscotch;\n\n"
      + "hierarchical\n{\n    n               (2 2 2);\n    order           xyz;\n}\n")

    w(CASE / "system" / "fvSchemes", foam_hdr("dictionary", "system", "fvSchemes")
      + "ddtSchemes\n{\n    default         backward;\n}\n\n"
      + "gradSchemes\n{\n    default         Gauss linear;\n    grad(U)         cellLimited Gauss linear 1;\n}\n\n"
      + "divSchemes\n{\n    default         none;\n"
      + "    div(phi,U)      Gauss linearUpwind limited;\n"
      + "    div(phi,k)      Gauss limitedLinear 1;\n"
      + "    div(phi,omega)  Gauss limitedLinear 1;\n"
      + "    div((nuEff*dev2(T(grad(U))))) Gauss linear;\n}\n\n"
      + "laplacianSchemes\n{\n    default         Gauss linear corrected;\n}\n\n"
      + "interpolationSchemes\n{\n    default         linear;\n}\n\n"
      + "snGradSchemes\n{\n    default         corrected;\n}\n\n"
      + "wallDist\n{\n    method meshWave;\n}\n")

    w(CASE / "system" / "fvSolution", foam_hdr("dictionary", "system", "fvSolution")
      + "solvers\n{\n"
      + "    p\n    {\n        solver          GAMG;\n        smoother        GaussSeidel;\n        tolerance       1e-6;\n        relTol          0.05;\n    }\n"
      + "    pFinal\n    {\n        $p;\n        relTol          0;\n    }\n"
      + '    "(U|k|omega)"\n    {\n        solver          smoothSolver;\n        smoother        symGaussSeidel;\n        tolerance       1e-7;\n        relTol          0.1;\n    }\n'
      + '    "(U|k|omega)Final"\n    {\n        $U;\n        relTol          0;\n    }\n'
      + "    Phi { $p; }\n"
      + "}\n\n"
      + "PIMPLE\n{\n    momentumPredictor yes;\n    nNonOrthogonalCorrectors 1;\n    nOuterCorrectors 2;\n    nCorrectors     2;\n}\n\n"
      + "relaxationFactors\n{\n    equations\n    {\n        \".*\"            1.0;\n    }\n}\n")

    w(CASE / "system" / "functions", foam_hdr("dictionary", "system", "functions")
      + "forcesBody\n{\n"
      + "    type            forces;\n"
      + '    libs            ("libforces.so");\n'
      + "    writeControl    runTime;\n"
      + "    writeInterval   0.008;\n"
      + "    log             no;\n"
      + "    patches         (rocket);\n"
      + "    rho             rhoInf;\n"
      + f"    rhoInf          {rho:.6f};\n"
      + "    CofR            (2.55 0 0);\n"
      + "}\n\n"
      + "slicesAnim\n{\n"
      + "    type            surfaces;\n"
      + '    libs            ("libsampling.so");\n'
      + "    writeControl    runTime;\n"
      + "    writeInterval   0.02;\n"
      + "    surfaceFormat   raw;\n"
      + "    fields          (p U);\n"
      + "    interpolationScheme cellPoint;\n"
      + "    surfaces\n    {\n"
      + "        xSlice\n        {\n            type            cutPlane;\n            point           (2.80 0 0);\n            normal          (1 0 0);\n            interpolate     true;\n        }\n"
      + "        ySlice\n        {\n            type            cutPlane;\n            point           (0 0 0);\n            normal          (0 1 0);\n            interpolate     true;\n        }\n    }\n"
      + "}\n")

    w(CASE / "system" / "controlDict", foam_hdr("dictionary", "system", "controlDict")
      + "solver          incompressibleFluid;\n\n"
      + "startFrom       startTime;\n"
      + "startTime       0;\n"
      + "stopAt          endTime;\n"
      + "endTime         2.00;\n"
      + "deltaT          0.004;\n"
      + "adjustTimeStep  yes;\n"
      + "maxCo           2.0;\n"
      + "maxDeltaT       0.008;\n"
      + "writeControl    adjustableRunTime;\n"
      + "writeInterval   0.02;\n"
      + "purgeWrite      0;\n"
      + "writeFormat     binary;\n"
      + "writePrecision  6;\n"
      + "writeCompression off;\n"
      + "timeFormat      general;\n"
      + "timePrecision   6;\n"
      + "runTimeModifiable true;\n")

    print(f"Generated transient OpenFOAM 14 case at: {CASE}")


if __name__ == "__main__":
    main()
