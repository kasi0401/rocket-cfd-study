#!/bin/bash
. /opt/openfoam14/etc/bashrc
set -e

SRC_BASE="/mnt/c/Users/susha/OneDrive/Desktop/New folder (2)/rocket_cfd_study/openfoam_runs/sweep"
MESH_REF="/home/susha/openfoam_rocket_cfd/mesh_medium/constant/polyMesh"
WORK_BASE="/home/susha/openfoam_rocket_cfd/sweep"
OUT_BASE="/mnt/c/Users/susha/OneDrive/Desktop/New folder (2)/rocket_cfd_study/cfd_raw/sweep"

if [ ! -d "$MESH_REF" ]; then
    echo "ERROR: Reference medium polyMesh missing at $MESH_REF"
    exit 1
fi

rm -rf "$WORK_BASE" "$OUT_BASE"
mkdir -p "$WORK_BASE" "$OUT_BASE"

# Also copy a06_u20 from mesh_study/medium into sweep output for completeness
cp -r "/mnt/c/Users/susha/OneDrive/Desktop/New folder (2)/rocket_cfd_study/cfd_raw/mesh_study/medium" "$OUT_BASE/a06_u20"

CASES="a00_u20 a02_u20 a04_u20 a08_u20 a10_u20 a12_u20 am06_u20 a20_u20 a30_u20 a45_u20 a60_u20 a75_u20 a90_u20 a06_u05 a06_u10 a06_u30"

COUNT=0
TOTAL=16
for NAME in $CASES; do
    COUNT=$((COUNT+1))
    WORK="$WORK_BASE/$NAME"
    OUT="$OUT_BASE/$NAME"
    T0=$(date +%s)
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
    T1=$(date +%s)
    echo "[$COUNT/$TOTAL] DONE $NAME in $((T1-T0)) s"
done
echo "ALL SWEEP CASES COMPLETE"
