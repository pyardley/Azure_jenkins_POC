# Ruby, Node, Chromium, and a checkout of hmcts/hwf-publicapp.
# The Jenkins remoting jar is downloaded from the controller at start so it
# matches that controller.
#
# If Docker Hub drops the Ruby pull, tag the Google mirror first:
#   docker pull mirror.gcr.io/library/ruby:4.0.9-bookworm
#   docker tag mirror.gcr.io/library/ruby:4.0.9-bookworm ruby:4.0.9-bookworm

FROM ruby:4.0.9-bookworm@sha256:862aacfe5415f2dcb399677d9139963ef4cd989140096cf723a91256ae8a9de3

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
ARG NODE_SHA256_X64=219a152ea859861d75adea578bdec3dce8143853c13c5187f40c40e77b0143b2
ARG NODE_SHA256_ARM64=c86830dedf77f8941faa6c5a9c863bdfdd1927a336a46943decc06a38f80bfb2
ARG TEMURIN_RELEASE=jdk-21.0.13.1+2
ARG TEMURIN_FILE_VERSION=21.0.13.1_2
ARG TEMURIN_SHA256_X64=18f44fab9065217f3ba61d0eef8a7b5f3c3713aa7293001b0d4ac10ede3850f0
ARG TEMURIN_SHA256_AARCH64=52bc58323d9266538a6361a3cf8365fc1186dd9510d7f33f623681c4aabb7e72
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
         amd64) NODE_ARCH=x64; NODE_SHA256="$NODE_SHA256_X64" ;; \
         arm64) NODE_ARCH=arm64; NODE_SHA256="$NODE_SHA256_ARM64" ;; \
         *) echo "unsupported architecture: $arch"; exit 1 ;; \
       esac \
    && mkdir -p /opt/node \
    && curl -fsSL -o /tmp/node.tar.gz "https://nodejs.org/dist/v${NODE_VERSION}/node-v${NODE_VERSION}-linux-${NODE_ARCH}.tar.gz" \
    && echo "${NODE_SHA256}  /tmp/node.tar.gz" | sha256sum -c - \
    && tar -xzf /tmp/node.tar.gz -C /opt/node --strip-components=1 \
    && rm /tmp/node.tar.gz \
    && corepack enable \
    && corepack prepare yarn@4.18.1 --activate \
    && chrome="$(command -v chromium || command -v chromium-browser)" \
    && ln -sfn "$chrome" /usr/local/bin/google-chrome \
    && ln -sfn "$(command -v chromedriver)" /usr/local/bin/chromedriver \
    && google-chrome --version \
    && chromedriver --version \
    && gem install bundler -v 4.0.13 \
    && useradd --create-home --home-dir /home/jenkins --uid 1000 --shell /bin/bash jenkins \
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
    && bundle _4.0.13_ exec rails runner 'puts "booted #{Rails.env}"' \
    && chown -R jenkins:jenkins /opt/hwf-deps /home/jenkins

# The Jenkins controller is Java 21. Bookworm's default JRE is 17, which
# the remoting jar refuses. Temurin 21 is installed beside it.
RUN arch="$(dpkg --print-architecture)" \
    && case "$arch" in \
         amd64) TEMURIN_ARCH=x64; TEMURIN_SHA256="$TEMURIN_SHA256_X64" ;; \
         arm64) TEMURIN_ARCH=aarch64; TEMURIN_SHA256="$TEMURIN_SHA256_AARCH64" ;; \
         *) echo "unsupported architecture: $arch"; exit 1 ;; \
       esac \
    && curl -fsSL -o /tmp/jre.tar.gz "https://github.com/adoptium/temurin21-binaries/releases/download/$(echo "$TEMURIN_RELEASE" | sed 's/+/%2B/')/OpenJDK21U-jre_${TEMURIN_ARCH}_linux_hotspot_${TEMURIN_FILE_VERSION}.tar.gz" \
    && echo "${TEMURIN_SHA256}  /tmp/jre.tar.gz" | sha256sum -c - \
    && mkdir -p /opt/java \
    && tar -xzf /tmp/jre.tar.gz -C /opt/java --strip-components=1 \
    && rm /tmp/jre.tar.gz \
    && ln -sfn /opt/java/bin/java /usr/local/bin/java \
    && java -version 2>&1 | grep 'version "21'

COPY entrypoint.sh /usr/local/bin/hwf-agent.sh
COPY block-imds.sh /usr/local/bin/block-imds.sh
RUN chmod 755 /usr/local/bin/hwf-agent.sh /usr/local/bin/block-imds.sh \
    && apt-get update \
    && apt-get install -y --no-install-recommends iptables \
    && rm -rf /var/lib/apt/lists/*

# The entrypoint blocks IMDS, then drops to jenkins. It needs to start as root.
USER root
ENV HOME=/home/jenkins
WORKDIR /home/jenkins/agent
ENTRYPOINT ["/usr/local/bin/block-imds.sh"]
