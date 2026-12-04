#!/bin/sh
# Run on the Mac, from the project root:
#   sh jenkins/check-seed-auth.sh
# Prints statuses only. Does not print the API token.
set -eu

cd "$(dirname "$0")/.."

echo "=== ps ==="
docker compose ps

echo "=== init ==="
docker compose logs jenkins 2>&1 | grep -E "API tokens are installed|Jenkins init failed|init timed out" | tail -n 20 || true

echo "=== auth ==="
docker compose exec -T jenkins sh -c '
raw=$(curl -s -o /dev/null -w "%{http_code}" -u "seed-builder:${SEED_API_TOKEN}" http://127.0.0.1:8080/whoAmI/api/json)
tok=$(printf "%s" "$SEED_API_TOKEN" | tr "[:upper:]" "[:lower:]")
low=$(curl -s -o /dev/null -w "%{http_code}" -u "seed-builder:${tok}" http://127.0.0.1:8080/whoAmI/api/json)
printf "length %s\n" "${#SEED_API_TOKEN}"
printf "as_stored %s\n" "$raw"
printf "lowercase %s\n" "$low"
'

echo "lowercase 200: the token is accepted. Run: docker compose run --rm seed"
echo "lowercase 401: the capitals were not the cause. Leave the controller running."
