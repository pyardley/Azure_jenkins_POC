#!/bin/bash
set -eu
mkdir -p /var/jenkins_agent_secret
chown jenkins:jenkins /var/jenkins_agent_secret
exec gosu jenkins /usr/local/bin/jenkins.sh "$@"
