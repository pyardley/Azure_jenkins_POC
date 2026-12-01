#!/bin/bash
# Stages shared by the Jenkinsfile and the local app container.
# A failing command exits the shell. The EXIT trap prints the stage footer
# after that, so a long Cucumber log still ends with the runtime flags.

set -euo pipefail

checkout_app() {
  find . -mindepth 1 -maxdepth 1 -exec rm -rf {} +
  cp -a /opt/hwf-publicapp/. .
  cp /workspace/pipeline/overlay/zz_ci_chrome.rb features/support/zz_ci_chrome.rb
  git config --global --add safe.directory /opt/hwf-publicapp
  git config --global --add safe.directory "$PWD"
  local actual
  actual="$(git rev-parse HEAD)"
  echo "commit=${actual}"
  if [[ -n "${HWF_REF:-}" && "${HWF_REF}" != "${actual}" ]]; then
    echo "Baked tree is ${actual}. HWF_REF is ${HWF_REF}."
    exit 1
  fi
}

prepare() {
  python3 /workspace/pipeline/scripts/prepare_failure.py \
    --mode "${FAILURE_MODE:?FAILURE_MODE is required}" \
    --workspace "$PWD"
  echo "failure_mode=${FAILURE_MODE}"
}

load_flags() {
  if [[ -f .failure_env ]]; then
    set -a
    # shellcheck disable=SC1091
    source ./.failure_env
    set +a
  fi
}

print_flags() {
  echo "runtime_flags:"
  if [[ -s .failure_env ]]; then
    sed 's/^/+ /' .failure_env
  else
    echo "+ none"
  fi
}

finish() {
  local status=$?
  set +e
  if [[ -f .bury_tail ]]; then
    python3 /workspace/pipeline/scripts/bury_tail.py
  fi
  if [[ -f .failure_note ]]; then
    cat .failure_note
  fi
  print_flags
  echo "--- stage ${STAGE_NAME:-unknown} finished exit=${status} ---"
  exit "$status"
}

run_build() {
  STAGE_NAME="Build"
  trap finish EXIT
  load_flags
  ln -sfn /opt/hwf-deps/node_modules node_modules
  bundle check
  yarn install --immutable
  yarn build:css
  yarn build
  if [[ ! -f config/settings.yml ]]; then
    echo "missing config: config/settings.yml is absent"
    exit 1
  fi
  bundle exec rails runner 'puts "booted #{Rails.env}"'
}

run_unit() {
  STAGE_NAME="Unit test"
  trap finish EXIT
  load_flags
  mkdir -p tmp/test
  bundle exec rspec -t '~smoke' --format progress --format RspecJunitFormatter --out tmp/test/rspec.xml
  bundle exec rubocop
}

run_features() {
  STAGE_NAME="Feature test"
  trap finish EXIT
  load_flags
  mkdir -p tmp/test/cucumber-functional features/cucumber-report
  export CUCUMBER_PUBLISH_QUIET=true
  bundle exec cucumber features \
    --tags 'not @accessibility and not @wip and not @cross-service' \
    --format pretty \
    --format junit \
    --out tmp/test/cucumber-functional \
    --strict
}
