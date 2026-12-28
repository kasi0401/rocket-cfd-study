#!/bin/bash
. /opt/openfoam14/etc/bashrc
set -e

SRC_BASE="/mnt/c/Users/susha/OneDrive/Desktop/New folder (2)/rocket_cfd_study/openfoam_runs"
WORK_BASE="/home/susha/openfoam_rocket_cfd"
OUT_BASE="/mnt/c/Users/susha/OneDrive/Desktop/New folder (2)/rocket_cfd_study/cfd_raw/mesh_study"

mkdir -p "$WORK_BASE" "$OUT_BASE"

for MESH in coarse medium fine; do
    echo "=========================================="
    echo "MESH STUDY: $MESH"
    echo "=========================================="
    WORK="$WORK_BASE/mesh_$MESH"
    OUT="$OUT_BASE/$MESH"
    rm -rf "$WORK" "$OUT"
    cp -r "$SRC_BASE/mesh_$MESH" "$WORK"
    mkdir -p "$OUT"
    cd "$WORK"

    surfaceFeatures > log.surfaceFeatures 2>&1
    blockMesh > log.blockMesh 2>&1
    decomposePar -copyZero > log.decomposeParMesh 2>&1
    T0=$(date +%s)
    mpirun -np 8 snappyHexMesh -parallel > log.snappyHexMesh 2>&1
    T1=$(date +%s)
    reconstructPar -constant > log.reconstructParMesh 2>&1
    rm -rf processor*
    checkMesh > log.checkMesh 2>&1 || true

    echo "Mesh time: $((T1-T0)) s"
    grep -E "cells:|Mesh OK|Max aspect ratio|Mesh non-orthogonality|Max skewness" log.checkMesh | head -n 10

    decomposePar -copyZero > log.decomposeParSolve 2>&1
    mpirun -np 8 potentialFoam -parallel > log.potentialFoam 2>&1
    T2=$(date +%s)
    mpirun -np 8 foamRun -parallel > log.foamRun 2>&1
    T3=$(date +%s)
    echo "Solve time: $((T3-T2)) s"

    # Copy compact logs & postProcessing outputs back to Windows folder
    cp log.checkMesh log.snappyHexMesh log.foamRun "$OUT/"
    cp -r postProcessing "$OUT/"
    # Clean processor dirs except for medium & fine (keep reconstructed constant/polyMesh in WSL for sweep!)
    rm -rf processor*
    echo "DONE $MESH (total $((T3-T0)) s)"
done
