# 2.580.3 LTS. Plugin versions in plugins.txt match this core.
FROM jenkins/jenkins:lts@sha256:161ec15b027ea80911256552191034bf2aaede1aa39dd06ca1fef60d9b585be5

USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends gosu ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY jenkins/plugins.txt /usr/share/jenkins/ref/plugins.txt
COPY jenkins/init.groovy /usr/share/jenkins/ref/init.groovy.d/init-hwf.groovy.override
# Optional, e.g. --build-arg PLUGIN_MIRROR=https://ftp-chi.osuosl.org/pub/jenkins
# when updates.jenkins.io redirects to a mirror this network cannot reach.
ARG PLUGIN_MIRROR=
RUN if [ -n "$PLUGIN_MIRROR" ]; then export JENKINS_UC_DOWNLOAD="$PLUGIN_MIRROR"; fi \
    && jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt

COPY jenkins/entrypoint.sh /usr/local/bin/hwf-entrypoint.sh
RUN chmod 755 /usr/local/bin/hwf-entrypoint.sh

ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/hwf-entrypoint.sh"]
ENV JAVA_OPTS="-Djenkins.install.runSetupWizard=false" \
    CASC_JENKINS_CONFIG="/var/jenkins_casc" \
    JENKINS_SLAVE_AGENT_PORT="-1"
