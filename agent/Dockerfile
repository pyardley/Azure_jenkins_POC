# Ruby, Node, Chromium, and a checkout of hmcts/hwf-publicapp.
# The Jenkins remoting jar is downloaded from the controller at start so it
# matches that controller.
#
# If Docker Hub drops the Ruby pull, tag the Google mirror first:
#   docker pull mirror.gcr.io/library/ruby:4.0.9-bookworm
#   docker tag mirror.gcr.io/library/ruby:4.0.9-bookworm ruby:4.0.9-bookworm

FROM ruby:4.0.9-bookworm

ENV LANG=C.UTF-8 \
    BUNDLE_PATH=/usr/local/bundle \
    BUNDLE_APP_CONFIG=/usr/local/bundle \
    BUNDLE_SILENCE_ROOT_WARNING=1 \
    BUNDLE_WITHOUT="" \
    GEM_HOME=/usr/local/bundle \
    HWF_REF=b1d15f83c0a9b08b1ef8d190b99a02ce600838e5 \
    RAILS_ENV=test \
    RACK_ENV=test \
    CI=true \
    NODE_OPTIONS=--openssl-legacy-provider \
    GOVUK_NOTIFY_API_KEY=mocked_in_tests \
    CUCUMBER_PUBLISH_ENABLED=false \
    SECRET_KEY_BASE=hwf-poc-test-only \
    CHROME_BIN=/usr/local/bin/google-chrome \
    CHROMEDRIVER_BIN=/usr/local/bin/chromedriver \
    YARN_CACHE_FOLDER=/opt/hwf-deps/yarn-cache \
    COREPACK_HOME=/opt/hwf-deps/corepack \
    PATH=/opt/node/bin:/usr/local/bundle/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

ARG NODE_VERSION=22.21.1
ARG TARGETARCH

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        bash \
        build-essential \
        ca-certificates \
        chromium \
        chromium-driver \
        curl \
        fonts-liberation \
        git \
        libffi-dev \
        libssl-dev \
        libyaml-dev \
        openjdk-17-jre-headless \
        python3 \
        shared-mime-info \
        tzdata \
        zlib1g-dev \
    && rm -rf /var/lib/apt/lists/* \
    && arch="${TARGETARCH:-}" \
    && if [ -z "$arch" ]; then \
         case "$(uname -m)" in \
           x86_64) arch=amd64 ;; \
           aarch64) arch=arm64 ;; \
           *) echo "unsupported architecture: $(uname -m)"; exit 1 ;; \
         esac; \
       fi \
    && case "$arch" in \
         amd64) NODE_ARCH=x64 ;; \
         arm64) NODE_ARCH=arm64 ;; \
         *) echo "unsupported architecture: $arch"; exit 1 ;; \
       esac \
    && mkdir -p /opt/node \
    && curl -fsSL "https://nodejs.org/dist/v${NODE_VERSION}/node-v${NODE_VERSION}-linux-${NODE_ARCH}.tar.gz" \
        | tar -xz -C /opt/node --strip-components=1 \
    && corepack enable \
    && corepack prepare yarn@4.18.1 --activate \
    && chrome="$(command -v chromium || command -v chromium-browser)" \
    && ln -sfn "$chrome" /usr/local/bin/google-chrome \
    && ln -sfn "$(command -v chromedriver)" /usr/local/bin/chromedriver \
    && google-chrome --version \
    && chromedriver --version \
    && gem install bundler -v 4.0.13 \
    && mkdir -p /opt/hwf-deps /home/jenkins/agent

RUN git init /opt/hwf-publicapp \
    && git -C /opt/hwf-publicapp remote add origin https://github.com/hmcts/hwf-publicapp.git \
    && git -C /opt/hwf-publicapp fetch --depth 1 origin "$HWF_REF" \
    && git -C /opt/hwf-publicapp checkout --detach FETCH_HEAD \
    && git -C /opt/hwf-publicapp rev-parse HEAD

WORKDIR /opt/hwf-publicapp

RUN bundle _4.0.13_ install --jobs=4 --retry=3 \
    && yarn install --immutable \
    && yarn build:css \
    && yarn build \
    && mv node_modules /opt/hwf-deps/node_modules \
    && bundle _4.0.13_ exec rails runner 'puts "booted #{Rails.env}"'

# The Jenkins controller is Java 21. Bookworm's default JRE is 17, which
# the remoting jar refuses. Temurin 21 is installed beside it.
RUN arch="$(dpkg --print-architecture)" \
    && case "$arch" in \
         amd64) TEMURIN_ARCH=x64 ;; \
         arm64) TEMURIN_ARCH=aarch64 ;; \
         *) echo "unsupported architecture: $arch"; exit 1 ;; \
       esac \
    && curl -fsSL -o /tmp/jre.tar.gz "https://api.adoptium.net/v3/binary/latest/21/ga/linux/${TEMURIN_ARCH}/jre/hotspot/normal/eclipse?project=jdk" \
    && mkdir -p /opt/java \
    && tar -xzf /tmp/jre.tar.gz -C /opt/java --strip-components=1 \
    && rm /tmp/jre.tar.gz \
    && ln -sfn /opt/java/bin/java /usr/local/bin/java \
    && java -version 2>&1 | grep 'version "21'

COPY entrypoint.sh /usr/local/bin/hwf-agent.sh
RUN chmod 755 /usr/local/bin/hwf-agent.sh

WORKDIR /home/jenkins/agent
ENTRYPOINT ["/usr/local/bin/hwf-agent.sh"]
