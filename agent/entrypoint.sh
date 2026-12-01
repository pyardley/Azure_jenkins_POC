#!/bin/bash
set -euo pipefail

echo "Waiting for the Jenkins agent secret..."
ready=0
for _ in $(seq 1 180); do
  if [[ -s /var/jenkins_agent_secret/secret ]]; then
    ready=1
    break
  fi
  sleep 2
done
if [[ "$ready" -ne 1 ]]; then
  echo "Agent secret did not appear."
  exit 1
fi

secret="$(tr -d '\r\n' < /var/jenkins_agent_secret/secret)"
mkdir -p /home/jenkins/agent

echo "Downloading the agent jar from the controller..."
ready=0
for _ in $(seq 1 90); do
  if curl -fsS -o /tmp/agent.jar http://jenkins:8080/jnlpJars/agent.jar; then
    ready=1
    break
  fi
  sleep 2
done
if [[ "$ready" -ne 1 ]]; then
  echo "Could not download the agent jar."
  exit 1
fi

exec java -jar /tmp/agent.jar \
  -url http://jenkins:8080 \
  -secret "$secret" \
  -name hwf \
  -webSocket \
  -workDir /home/jenkins/agent
