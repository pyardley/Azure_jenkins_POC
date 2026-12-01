#!/bin/bash
# One FAILURE_MODE outside Jenkins. Same stages as the Jenkinsfile.
set -euo pipefail
workdir=/tmp/hwf-run
rm -rf "$workdir"
mkdir -p "$workdir"
cd "$workdir"
# shellcheck disable=SC1091
source /workspace/pipeline/scripts/ci.sh
export FAILURE_MODE="${FAILURE_MODE:-none}"
checkout_app
prepare
run_build
run_unit
run_features
echo "local run passed for ${FAILURE_MODE}"
