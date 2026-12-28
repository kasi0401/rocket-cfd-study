#!/bin/bash
. /opt/openfoam14/etc/bashrc
set -e

SRC="/mnt/c/Users/susha/OneDrive/Desktop/rocket_cfd_study/openfoam_runs/transient_vortex_90_v2"
WORK="/home/susha/openfoam_rocket_cfd/transient_vortex_90_v2"
OUT="/mnt/c/Users/susha/OneDrive/Desktop/rocket_cfd_study/paraview_transient_vortex"

rm -rf "$WORK" "$OUT"
cp -r "$SRC" "$WORK"
cd "$WORK"

echo "=== surfaceFeatures ==="
surfaceFeatures > log.surfaceFeatures 2>&1
echo "=== blockMesh ==="
blockMesh > log.blockMesh 2>&1
echo "=== snappyHexMesh (8 procs) ==="
decomposePar -copyZero > log.decomposeParMesh 2>&1
T0=$(date +%s)
mpirun -np 8 snappyHexMesh -parallel > log.snappyHexMesh 2>&1
T1=$(date +%s)
reconstructPar -constant > log.reconstructParMesh 2>&1
rm -rf processor*
checkMesh > log.checkMesh 2>&1 || true
echo "SHM_OK in $((T1-T0)) s"
grep -E "cells:|Mesh OK|Max aspect ratio|Mesh non-orthogonality|Max skewness" log.checkMesh | head -n 10

echo "=== Transient PIMPLE Solve (8 procs, 2.00 s, write every 0.02 s = 100 frames) ==="
decomposePar -copyZero > log.decomposeParSolve 2>&1
T2=$(date +%s)
mpirun -np 8 foamRun -parallel > log.foamRun 2>&1 || { tail -n 50 log.foamRun; exit 1; }
T3=$(date +%s)
echo "SOLVE_OK in $((T3-T2)) s"

echo "=== Reconstruct all time folders for ParaView ==="
reconstructPar > log.reconstructParSolve 2>&1
rm -rf processor*
touch rocket.foam

echo "=== Stage compact outputs to Desktop ==="
mkdir -p "$OUT"
cp -r constant system 0 postProcessing rocket.foam "$OUT/"
# Copy binary time folders (every 0.02 s = 100 frames) for smooth ParaView playback
for d in 0.* 1.* 2 2.*; do
    if [ -d "$d" ]; then
        cp -r "$d" "$OUT/"
    fi
done
du -sh "$OUT"
echo "ALL TRANSIENT DONE"
