#!/bin/bash
# Stages shared by the Jenkinsfile and the local app container.
# Names follow the staff-app master stage view. Stages that need ACR, AKS, or
# Helm record a local stand-in and do not deploy.
# A failing command exits the shell. The EXIT trap prints the stage footer
# after that, so a long Cucumber log still ends with the runtime flags.

set -euo pipefail

begin_stage() {
  STAGE_NAME="$1"
  STAGE_STARTED="$(date +%s)"
  trap finish EXIT
  echo "--- stage ${STAGE_NAME} started ---"
}

run_logged() {
  local name="$1"
  shift
  set -o pipefail
  {
    begin_stage "$name"
    "$@"
  } 2>&1 | tee -a pipeline-log.txt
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
  write_pod_log
  print_flags
  echo "--- stage ${STAGE_NAME:-unknown} finished exit=${status} ---"
  record_stage "$status"
  exit "$status"
}

record_stage() {
  local status="$1"
  local result="SUCCESS"
  local now started duration
  if [[ "$status" -ne 0 ]]; then
    result="FAILURE"
  fi
  now="$(date +%s)"
  started="${STAGE_STARTED:-$now}"
  duration="$((now - started))"
  printf '%s|%s|%s\n' "${STAGE_NAME:-unknown}" "$result" "$duration" >> stage-results.txt
}

write_pod_log() {
  local dest=""
  case "${STAGE_NAME:-}" in
    "Smoke Test - AKS aat")
      dest="pods-logs-smoke/help-with-fees-publicapp-local.log"
      ;;
    "Functional Test - aat")
      dest="pods-logs-functional/help-with-fees-publicapp-local.log"
      ;;
    *)
      return
      ;;
  esac
  mkdir -p "$(dirname "$dest")"
  {
    echo "local stand-in for the ${STAGE_NAME} pod log"
    echo "pod: help-with-fees-publicapp-local"
    if [[ -f .failure_note ]]; then
      cat .failure_note
    fi
    if [[ -s .failure_env ]]; then
      echo "runtime_flags:"
      sed 's/^/+ /' .failure_env
    else
      echo "runtime_flags:"
      echo "+ none"
    fi
  } > "$dest"
}

checkout_app() {
  find . -mindepth 1 -maxdepth 1 \
    ! -name pipeline-log.txt \
    ! -name stage-results.txt \
    ! -name git-metadata.txt \
    ! -name failure-mode.txt \
    -exec rm -rf {} +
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
  cat > git-metadata.txt <<EOF
repository=https://github.com/hmcts/hwf-publicapp.git
revision=${actual}
branch=local
EOF
}

prepare() {
  python3 /workspace/pipeline/scripts/prepare_failure.py \
    --mode "${FAILURE_MODE:?FAILURE_MODE is required}" \
    --workspace "$PWD"
  printf '%s\n' "${FAILURE_MODE}" > failure-mode.txt
  echo "failure_mode=${FAILURE_MODE}"
}

checkout_and_prepare() {
  checkout_app
  prepare
}

load_flags() {
  local line key value
  [[ -f .failure_env ]] || return 0
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ -z "$line" || "$line" == \#* ]] && continue
    key="${line%%=*}"
    value="${line#*=}"
    if [[ "$line" != *=* || ! "$key" =~ ^[A-Z][A-Z0-9_]*$ ]]; then
      echo "ignored .failure_env line: not KEY=VALUE"
      continue
    fi
    case "$key" in
      PATH|HOME|SHELL|IFS|ENV|BASH_ENV|PS4|SHELLOPTS|BASHOPTS|LD_*|RUBY*|GEM_*|BUNDLE_*|NODE_*|JAVA_*|*_TOKEN|*PASSWORD*)
        echo "ignored .failure_env key ${key}"
        continue
        ;;
    esac
    export "$key=$value"
  done < .failure_env
}

print_flags() {
  echo "runtime_flags:"
  if [[ -s .failure_env ]]; then
    sed 's/^/+ /' .failure_env
  else
    echo "+ none"
  fi
}

note() {
  echo "local stand-in: $*"
}

run_build() {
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

run_static_checks() {
  load_flags
  echo "local stand-in: container image is not built on this controller"
  mkdir -p tmp/test
  bundle exec rspec -t '~smoke' --format progress --format RspecJunitFormatter --out tmp/test/rspec.xml
  bundle exec rubocop
}

run_smoke() {
  load_flags
  echo "local stand-in: smoke runs in this agent, not on an AKS cluster"
  mkdir -p tmp/test
  cat > tmp/test/smoke.xml <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<testsuite name="smoke" tests="1" failures="0" errors="0" skipped="0">
  <testcase classname="smoke" name="local stand-in" time="0"/>
</testsuite>
EOF
}

run_features() {
  load_flags
  echo "local stand-in: functional tests run in this agent, not on an AKS cluster"
  mkdir -p tmp/test/cucumber-functional features/cucumber-report
  export CUCUMBER_PUBLISH_QUIET=true
  bundle exec cucumber features \
    --tags 'not @accessibility and not @wip and not @cross-service' \
    --format pretty \
    --format junit \
    --out tmp/test/cucumber-functional \
    --strict
}
