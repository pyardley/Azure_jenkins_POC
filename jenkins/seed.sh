#!/bin/sh
# Queue one finished build for each FAILURE_MODE and print the build numbers.
set -eu

BASE="${JENKINS_URL%/}"
JOB="${BASE}${JOB_PATH:-/job/HMCTS_d_to_i/job/hwf-publicapp/job/master}"
JOB="${JOB%/}"
USER_NAME="${SEED_USER}"
# Jenkins hashes the lowercase hex. A capital A-F is stored and then rejected.
TOKEN=$(printf '%s' "${SEED_API_TOKEN}" | tr '[:upper:]' '[:lower:]')
JAR="$(mktemp)"
BODY="$(mktemp)"
HEADERS="$(mktemp)"
trap 'rm -f "$JAR" "$BODY" "$HEADERS"' EXIT

case "$JOB" in
  *hwf-staffapp*)
    AGENT="hwf-staffapp"
    DEFAULT_MODES="none rspec_failure cucumber_failure compile_error missing_config port_in_use"
    REPORT="seeded-builds-staffapp.txt"
    ;;
  *)
    AGENT="hwf"
    DEFAULT_MODES="none rspec_failure cucumber_failure compile_error buried_error flaky missing_config"
    REPORT="seeded-builds.txt"
    ;;
esac

echo "Waiting for Jenkins to accept seed-builder..."
ready=0
i=0
last_code=000
while [ "$i" -lt 60 ]; do
  last_code="$(curl -sS -c "$JAR" -b "$JAR" -o /dev/null -w "%{http_code}" -u "${USER_NAME}:${TOKEN}" "${BASE}/api/json" || true)"
  if [ "$last_code" = "200" ]; then
    ready=1
    break
  fi
  i=$((i + 1))
  sleep 5
done
if [ "$ready" -ne 1 ]; then
  echo "Jenkins did not become ready for seed-builder (last HTTP ${last_code})."
  exit 1
fi

echo "Waiting for the ${AGENT} agent..."
ready=0
i=0
while [ "$i" -lt 60 ]; do
  agent="$(curl -sS -c "$JAR" -b "$JAR" -u "${USER_NAME}:${TOKEN}" "${BASE}/computer/${AGENT}/api/json?tree=offline" || true)"
  case "$agent" in
    *'"offline":false'*)
      ready=1
      break
      ;;
  esac
  i=$((i + 1))
  sleep 5
done
if [ "$ready" -ne 1 ]; then
  echo "The ${AGENT} agent did not come online."
  exit 1
fi

crumb_body="$(curl -fsS -c "$JAR" -b "$JAR" -u "${USER_NAME}:${TOKEN}" "${BASE}/crumbIssuer/api/json")"
field="$(printf '%s' "$crumb_body" | sed -n 's/.*"crumbRequestField" *: *"\([^"]*\)".*/\1/p')"
crumb="$(printf '%s' "$crumb_body" | sed -n 's/.*"crumb" *: *"\([^"]*\)".*/\1/p')"
if [ -z "$field" ] || [ -z "$crumb" ]; then
  echo "Could not read a Jenkins crumb."
  exit 1
fi

report="failure_mode	build	result"
modes="${SEED_MODES:-$DEFAULT_MODES}"
for mode in $modes; do
  code="$(curl -sS -c "$JAR" -b "$JAR" -D "$HEADERS" -o "$BODY" -w "%{http_code}" \
    -u "${USER_NAME}:${TOKEN}" \
    -H "${field}: ${crumb}" \
    -X POST \
    --data "" \
    "${JOB}/buildWithParameters?FAILURE_MODE=${mode}")"
  case "$code" in
    200|201|302|303) ;;
    *)
      echo "Queueing ${mode} returned HTTP ${code}."
      exit 1
      ;;
  esac
  loc="$(sed -n 's/^[Ll]ocation:[[:space:]]*//p' "$HEADERS" | tr -d '\r' | tail -n 1)"
  if [ -z "$loc" ]; then
    echo "No queue location for ${mode}."
    exit 1
  fi
  case "$loc" in
    http*) item="$loc" ;;
    /*) item="${BASE}${loc}" ;;
    *) item="${BASE}/${loc}" ;;
  esac
  case "$item" in
    */) ;;
    *) item="${item}/" ;;
  esac

  number=""
  j=0
  while [ "$j" -lt 60 ]; do
    queued="$(curl -fsS -c "$JAR" -b "$JAR" -u "${USER_NAME}:${TOKEN}" "${item}api/json")"
    number="$(printf '%s' "$queued" | sed -n 's/.*"executable":{[^}]*"number" *: *\([0-9][0-9]*\).*/\1/p')"
    if [ -n "$number" ]; then
      break
    fi
    case "$queued" in
      *'"cancelled":true'*)
        echo "Queue item for ${mode} was cancelled."
        exit 1
        ;;
    esac
    j=$((j + 1))
    sleep 2
  done
  if [ -z "$number" ]; then
    echo "Timed out waiting for a build number for ${mode}."
    exit 1
  fi

  result=""
  k=0
  while [ "$k" -lt 180 ]; do
    build_json="$(curl -fsS -c "$JAR" -b "$JAR" -u "${USER_NAME}:${TOKEN}" "${JOB}/${number}/api/json?tree=result")"
    result="$(printf '%s' "$build_json" | sed -n 's/.*"result" *: *"\([A-Z][A-Z]*\)".*/\1/p')"
    if [ -n "$result" ]; then
      break
    fi
    k=$((k + 1))
    sleep 30
  done
  if [ -z "$result" ]; then
    echo "Timed out waiting for build ${number} (${mode})."
    exit 1
  fi
  line="${mode}	${number}	${result}"
  echo "$line"
  report="${report}
${line}"
done

printf '%s\n' "$report" > "/tmp/${REPORT}"
if ! cp "/tmp/${REPORT}" "/eval/${REPORT}"; then
  echo "Printed the build numbers above. Could not write /eval/${REPORT}."
fi
