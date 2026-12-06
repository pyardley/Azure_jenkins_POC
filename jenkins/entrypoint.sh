#!/bin/bash
set -eu
for name in JENKINS_ADMIN_PASSWORD MCP_READER_PASSWORD SEED_BUILDER_PASSWORD MCP_READER_API_TOKEN SEED_API_TOKEN; do
  case "${!name:-}" in
    ""|change-me|admin-local-only|reader-ui-local-only|seed-ui-local-only|11aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa|11bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb)
      echo "${name} is empty or a published example value. Run: python jenkins/generate_env.py" >&2
      exit 1
      ;;
  esac
done
mkdir -p /var/jenkins_agent_secret/hwf /var/jenkins_agent_secret/hwf-staffapp
chown -R jenkins:jenkins /var/jenkins_agent_secret
exec gosu jenkins /usr/local/bin/jenkins.sh "$@"
