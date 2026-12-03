#!/bin/bash
# Same post step for this controller and a production job.
# Publishing follows pipeline/bundle-target.env unless the job overrides it.
set -euo pipefail
DIR="${BUNDLE_SCRIPT_DIR:-$(cd "$(dirname "$0")" && pwd)}"
WORK="${WORKSPACE:-$PWD}"
python3 "$DIR/write_summary.py" \
  --build-number "${BUILD_NUMBER:?BUILD_NUMBER is required}" \
  --result "${BUILD_RESULT:?BUILD_RESULT is required}" \
  --workspace "$WORK" \
  --output "$WORK/build-summary.txt"
python3 "$DIR/publish_bundle.py" \
  --file "$WORK/build-summary.txt" \
  --build-number "${BUILD_NUMBER}"
