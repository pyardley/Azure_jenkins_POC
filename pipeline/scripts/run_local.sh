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
: > pipeline-log.txt
: > stage-results.txt
run_logged "Checkout" checkout_and_prepare
run_logged "ACR Migration Check" note "no ACR registry on this controller"
run_logged "Build" run_build
run_logged "Static checks / Container build" run_static_checks
run_logged "Promote Docker Image" note "no image registry on this controller"
run_logged "AKS deploy - aat" note "no AKS cluster on this controller"
run_logged "Smoke Test - AKS aat" run_smoke
run_logged "Functional Test - aat" run_features
run_logged "Uninstall Helm Release - aat" note "no Helm release on this controller"
run_logged "Publish Helm chart" note "no Helm chart is published from this controller"
run_logged "prod build promotion" note "no production promotion from this controller"
run_logged "Sync Branches with Master" note "no branch sync from this controller"
export BUILD_NUMBER="${BUILD_NUMBER:-0}"
export BUILD_RESULT=SUCCESS
export BUNDLE_SCRIPT_DIR=/workspace/pipeline/scripts
export WORKSPACE="$workdir"
bash /workspace/pipeline/scripts/bundle-post.sh
echo "local run passed for ${FAILURE_MODE}"
