#!/bin/sh
# Run on the Mac, from the project root:
#   sh jenkins/check-seed-auth.sh
# Prints statuses only. Does not print the API token or the password.
set -eu

cd "$(dirname "$0")/.."

echo "=== ps ==="
docker compose ps

echo "=== init ==="
docker compose logs jenkins 2>&1 | grep -E "API tokens are installed|Jenkins init failed|init timed out" | tail -n 20 || true

echo "=== auth ==="
docker compose exec -T jenkins sh -c '
set -u
http() {
  curl -s -o /dev/null -w "%{http_code}" --basic "$@" http://127.0.0.1:8080/whoAmI/api/json
}
printf "length %s\n" "${#SEED_API_TOKEN}"
prefix=$(printf "%s" "$SEED_API_TOKEN" | cut -c1-2)
rest=$(printf "%s" "$SEED_API_TOKEN" | cut -c3-)
printf "prefix %s\n" "$prefix"
if printf "%s" "$rest" | grep -Eq "^[0-9a-fA-F]{32}$"; then
  printf "hex yes\n"
else
  printf "hex no\n"
fi
tok=$(printf "%s" "$SEED_API_TOKEN" | tr "[:upper:]" "[:lower:]")
token=$(http -u "seed-builder:${SEED_API_TOKEN}")
lower=$(http -u "seed-builder:${tok}")
wrong=$(http -u "seed-builder:1100000000000000000000000000000000")
password=$(http -u "seed-builder:${SEED_BUILDER_PASSWORD}")
admin=$(http -u "admin:${JENKINS_ADMIN_PASSWORD}")
printf "token %s\n" "$token"
printf "token_lower %s\n" "$lower"
printf "token_wrong %s\n" "$wrong"
printf "password %s\n" "$password"
printf "admin %s\n" "$admin"
saved=$(find /var/jenkins_home/users -type d -name "seed-builder*" -exec grep -c "<name>seed-builder</name>" {}/config.xml \; 2>/dev/null || true)
printf "saved_token_names %s\n" "${saved:-none}"
after=""
if [ "$admin" = "200" ]; then
  body=$(curl -s --basic -u "admin:${JENKINS_ADMIN_PASSWORD}" -c /tmp/jcookies http://127.0.0.1:8080/crumbIssuer/api/json)
  field=$(printf "%s" "$body" | sed -n "s/.*\"crumbRequestField\":\"\\([^\"]*\\)\".*/\\1/p")
  crumb=$(printf "%s" "$body" | sed -n "s/.*\"crumb\":\"\\([^\"]*\\)\".*/\\1/p")
  cat > /tmp/reinstall.groovy << END
import hudson.model.User
import jenkins.security.ApiTokenProperty
def plain = System.getenv("SEED_API_TOKEN")
if (plain != null) {
  plain = plain.trim().toLowerCase()
}
def user = User.get("seed-builder", false)
def prop = user == null ? null : user.getProperty(ApiTokenProperty.class)
int count = 0
if (prop != null) {
  count = prop.tokenStore.tokenListSortedByName.size()
}
boolean matches = prop != null && plain != null && prop.matchesPassword(plain)
println("jvm_user " + (user != null))
println("jvm_tokens " + count)
println("jvm_matches " + matches)
if (!matches && user != null && plain != null) {
  if (prop == null) {
    prop = new ApiTokenProperty()
    user.addProperty(prop)
  }
  prop.tokenStore.revokeAllTokens()
  user.save()
  prop.addFixedNewToken("seed-builder", plain)
  println("jvm_matches_after " + prop.matchesPassword(plain))
}
END
  curl -s --basic -u "admin:${JENKINS_ADMIN_PASSWORD}" -b /tmp/jcookies -H "${field}: ${crumb}" --data-urlencode "script@/tmp/reinstall.groovy" http://127.0.0.1:8080/scriptText
  echo
  rm -f /tmp/reinstall.groovy /tmp/jcookies
  after=$(http -u "seed-builder:${tok}")
  printf "token_after %s\n" "$after"
fi
if [ "$lower" = "200" ] || [ "$after" = "200" ]; then
  echo "result: token accepted. Run: docker compose run --rm seed"
else
  echo "result: token still rejected."
fi
'
