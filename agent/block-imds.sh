#!/bin/bash
# Build containers must not be able to mint the VM identity's tokens.
# Publishing goes through the publisher service, which is allowed to reach IMDS.
set -euo pipefail

if ! iptables -A OUTPUT -d 169.254.169.254/32 -p tcp -j REJECT; then
  echo "Could not block the instance metadata service. Refusing to start the agent." >&2
  exit 1
fi

exec runuser -u jenkins -- /usr/local/bin/hwf-agent.sh
