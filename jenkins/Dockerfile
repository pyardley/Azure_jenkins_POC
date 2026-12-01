FROM jenkins/jenkins:lts

USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends gosu ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY jenkins/plugins.txt /usr/share/jenkins/ref/plugins.txt
COPY jenkins/init.groovy /usr/share/jenkins/ref/init.groovy.d/init-hwf.groovy
RUN jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt

COPY jenkins/entrypoint.sh /usr/local/bin/hwf-entrypoint.sh
RUN chmod 755 /usr/local/bin/hwf-entrypoint.sh

ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/hwf-entrypoint.sh"]
ENV JAVA_OPTS="-Djenkins.install.runSetupWizard=false" \
    CASC_JENKINS_CONFIG="/var/jenkins_casc/casc.yaml" \
    JENKINS_SLAVE_AGENT_PORT="-1"
