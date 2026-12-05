#!/bin/bash
# Stages shared by the Jenkinsfile and the local app container.
# Names follow the staff-app master stage view. Stages that need ACR, AKS, or
# Helm record a local stand-in and do not deploy.
# A failing command exits the shell. The EXIT trap prints the stage footer
# after that, so a long Cucumber log still ends with the runtime flags.

set -euo pipefail

HWF_APP="${HWF_APP:-publicapp}"
LOCAL_SERVER_PATTERN='tcp://0.0.0.0:3000'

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
  if [[ "$HWF_APP" == staffapp && "${STAGE_NAME:-}" == "Functional Test - aat" ]]; then
    stop_local_server
  fi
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
  local pod="help-with-fees-${HWF_APP}-local"
  case "${STAGE_NAME:-}" in
    "Smoke Test - AKS aat")
      dest="pods-logs-smoke/${pod}.log"
      ;;
    "Functional Test - aat")
      dest="pods-logs-functional/${pod}.log"
      ;;
    *)
      return
      ;;
  esac
  mkdir -p "$(dirname "$dest")"
  {
    echo "local stand-in for the ${STAGE_NAME} pod log"
    echo "pod: ${pod}"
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
  local tree="/opt/hwf-${HWF_APP}"
  if [[ "$HWF_APP" == staffapp ]]; then
    stop_local_server
  fi
  find . -mindepth 1 -maxdepth 1 \
    ! -name pipeline-log.txt \
    ! -name stage-results.txt \
    ! -name git-metadata.txt \
    ! -name failure-mode.txt \
    -exec rm -rf {} +
  cp -a "${tree}/." .
  if [[ "$HWF_APP" == staffapp ]]; then
    cp /workspace/pipeline/overlay/zz_ci_chrome_staffapp.rb features/support/zz_ci_chrome.rb
    cp /workspace/pipeline/overlay/zz_ci_apparition.rb spec/support/zz_ci_apparition.rb
  else
    cp /workspace/pipeline/overlay/zz_ci_chrome.rb features/support/zz_ci_chrome.rb
  fi
  git config --global --add safe.directory "$tree"
  git config --global --add safe.directory "$PWD"
  local actual
  actual="$(git rev-parse HEAD)"
  echo "commit=${actual}"
  if [[ -n "${HWF_REF:-}" && "${HWF_REF}" != "${actual}" ]]; then
    echo "Baked tree is ${actual}. HWF_REF is ${HWF_REF}."
    exit 1
  fi
  cat > git-metadata.txt <<EOF
repository=https://github.com/hmcts/hwf-${HWF_APP}.git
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
  if [[ "$HWF_APP" == staffapp ]]; then
    run_staff_build
    return
  fi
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
  if [[ "$HWF_APP" == staffapp ]]; then
    run_staff_static_checks
    return
  fi
  load_flags
  echo "local stand-in: container image is not built on this controller"
  mkdir -p tmp/test
  bundle exec rspec -t '~smoke' --format progress --format RspecJunitFormatter --out tmp/test/rspec.xml
  bundle exec rubocop
}

run_smoke() {
  load_flags
  echo "local stand-in: smoke runs in this agent, not on an AKS cluster"
  if [[ "$HWF_APP" == staffapp ]]; then
    staff_env
    bundle exec rake test:smoke
    local_server_check
  fi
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
  if [[ "$HWF_APP" == staffapp ]]; then
    staff_env
    bundle exec rake test:functional
    return
  fi
  bundle exec cucumber features \
    --tags 'not @accessibility and not @wip and not @cross-service' \
    --format pretty \
    --format junit \
    --out tmp/test/cucumber-functional \
    --strict
}

# The staff app reads .env.test through dotenv, which does not override
# variables that are already set. The Jenkinsfile sets the public app's key.
staff_env() {
  unset GOVUK_NOTIFY_API_KEY
}

wait_for_postgres() {
  local i
  for i in $(seq 1 30); do
    if pg_isready -q -h "${DB_HOST:-localhost}" -p "${DB_PORT:-5432}"; then
      return 0
    fi
    sleep 2
  done
  echo "postgres at ${DB_HOST:-localhost}:${DB_PORT:-5432} did not answer"
  exit 1
}

run_staff_build() {
  load_flags
  staff_env
  ln -sfn /opt/hwf-deps/node_modules node_modules
  bundle check
  yarn install --immutable
  if [[ ! -f config/settings.yml ]]; then
    echo "missing config: config/settings.yml is absent"
    exit 1
  fi
  bundle exec rake assets:precompile
  bundle exec rails runner 'puts "booted #{Rails.env}"'
  wait_for_postgres
  bundle exec rails db:create db:schema:load
  bundle exec rake 'parallel:create[4]' 'parallel:load_schema[4]'
}

run_staff_static_checks() {
  load_flags
  staff_env
  echo "local stand-in: container image is not built on this controller"
  mkdir -p tmp/test
  local status=0
  bundle exec rake test || status=$?
  rm -f tmp/test/rspec_parallel*.xml
  return "$status"
}

# Jenkins kills a step's processes when the step ends unless they carry the
# dontKillMe cookie, so a server started here can outlive the Smoke stage.
local_server_check() {
  local code="000"
  local i
  mkdir -p log tmp/pids
  JENKINS_NODE_COOKIE=dontKillMe BUILD_ID=dontKillMe \
    setsid nohup bundle exec rails server -e test -b 0.0.0.0 -p 3000 -P tmp/pids/smoke-server.pid \
    > log/smoke-server.log 2>&1 < /dev/null &
  for i in $(seq 1 90); do
    code="$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:3000/health/liveness || true)"
    [[ "$code" != "000" ]] && break
    sleep 1
  done
  echo "smoke: GET /health/liveness returned ${code}"
  if [[ "${SMOKE_KEEP_SERVER:-}" != "1" ]]; then
    stop_local_server
  fi
}

stop_local_server() {
  pkill -f "$LOCAL_SERVER_PATTERN" 2>/dev/null || true
  pkill -f 'rails server -e test -b 0.0.0.0 -p 3000' 2>/dev/null || true
}
