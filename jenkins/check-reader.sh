#!/bin/sh
# Confirm mcp-reader can read the job at JOB_PATH and cannot build or open the script console.
set -eu
unset SEED_API_TOKEN

BASE="${JENKINS_URL%/}"
# CHECK_APP=staffapp selects the staff job. JOB_PATH still overrides either default.
if [ "${CHECK_APP:-publicapp}" = "staffapp" ]; then
  JOB_PATH="${JOB_PATH:-/job/HMCTS_d_to_i/job/hwf-staffapp/job/master}"
else
  JOB_PATH="${JOB_PATH:-/job/HMCTS_d_to_i/job/hwf-publicapp/job/master}"
fi
JOB_PATH="${JOB_PATH%/}"
JOB="${BASE}${JOB_PATH}"
USER_NAME="${CHECK_USER}"
TOKEN=$(printf '%s' "${CHECK_TOKEN}" | tr '[:upper:]' '[:lower:]')
JAR="$(mktemp)"
BODY="$(mktemp)"
trap 'rm -f "$JAR" "$BODY"' EXIT

code="$(curl -sS -c "$JAR" -b "$JAR" -o "$BODY" -w "%{http_code}" -u "${USER_NAME}:${TOKEN}" "${JOB}/api/json")"
if [ "$code" != "200" ]; then
  echo "Reading ${JOB_PATH} returned HTTP ${code}, expected 200."
  exit 1
fi

crumb_body="$(curl -fsS -c "$JAR" -b "$JAR" -u "${USER_NAME}:${TOKEN}" "${BASE}/crumbIssuer/api/json")"
field="$(printf '%s' "$crumb_body" | sed -n 's/.*"crumbRequestField" *: *"\([^"]*\)".*/\1/p')"
crumb="$(printf '%s' "$crumb_body" | sed -n 's/.*"crumb" *: *"\([^"]*\)".*/\1/p')"
if [ -z "$field" ] || [ -z "$crumb" ]; then
  echo "Could not read a Jenkins crumb."
  exit 1
fi

code="$(curl -sS -c "$JAR" -b "$JAR" -o "$BODY" -w "%{http_code}" \
  -u "${USER_NAME}:${TOKEN}" \
  -H "${field}: ${crumb}" \
  -X POST \
  --data "" \
  "${JOB}/buildWithParameters?FAILURE_MODE=none")"
if [ "$code" != "403" ]; then
  echo "Build endpoint returned HTTP ${code}, expected 403."
  exit 1
fi
if ! grep -q "Job/Build" "$BODY"; then
  echo "Build refusal did not mention Job/Build."
  exit 1
fi

code="$(curl -sS -c "$JAR" -b "$JAR" -o "$BODY" -w "%{http_code}" -u "${USER_NAME}:${TOKEN}" "${BASE}/script")"
if [ "$code" != "403" ]; then
  echo "Script console returned HTTP ${code}, expected 403."
  exit 1
fi

# The credentials plugin answers 404 here to a user without Credentials/View.
code="$(curl -sS -c "$JAR" -b "$JAR" -o "$BODY" -w "%{http_code}" -u "${USER_NAME}:${TOKEN}" "${BASE}/credentials/store/system/domain/_/api/json")"
if [ "$code" != "403" ] && [ "$code" != "404" ]; then
  echo "Credential store returned HTTP ${code}, expected 403 or 404."
  exit 1
fi

echo "mcp-reader can read ${JOB_PATH} and was refused build, script, and credentials."
