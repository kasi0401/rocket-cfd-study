#!/bin/bash
. /opt/openfoam14/etc/bashrc
set -e
SRC_BASE="/mnt/c/Users/susha/OneDrive/Desktop/New folder (2)/rocket_cfd_study/openfoam_runs/sweep"
MESH_REF="/home/susha/openfoam_rocket_cfd/mesh_medium/constant/polyMesh"
WORK_BASE="/home/susha/openfoam_rocket_cfd/sweep"
OUT_BASE="/mnt/c/Users/susha/OneDrive/Desktop/New folder (2)/rocket_cfd_study/cfd_raw/sweep"
for NAME in a80_u20 a85_u20; do
    WORK="$WORK_BASE/$NAME"
    OUT="$OUT_BASE/$NAME"
    rm -rf "$WORK" "$OUT"
    cp -r "$SRC_BASE/$NAME" "$WORK"
    cp -r "$MESH_REF" "$WORK/constant/polyMesh"
    mkdir -p "$OUT"
    cd "$WORK"
    decomposePar -copyZero > log.decomposePar 2>&1
    mpirun -np 8 potentialFoam -parallel > log.potentialFoam 2>&1
    mpirun -np 8 foamRun -parallel > log.foamRun 2>&1
    cp log.foamRun "$OUT/"
    cp -r postProcessing "$OUT/"
    cd "$WORK_BASE"
    rm -rf "$WORK"
    echo "DONE $NAME"
done
