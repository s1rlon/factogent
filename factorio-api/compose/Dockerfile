# Headless Factorio for the LAN join-and-watch demo host.
# Downloads the public headless tarball at build time (same contract as .cursor/install.sh).
# Never COPY/commit the Factorio binary.
ARG FACTORIO_VERSION=2.1.25

FROM debian:bookworm-slim

ARG FACTORIO_VERSION
ENV FACTORIO_VERSION=${FACTORIO_VERSION}

RUN apt-get update \
  && apt-get install -y --no-install-recommends ca-certificates curl openssl xz-utils \
  && rm -rf /var/lib/apt/lists/*

# Public headless build: https://factorio.com/get-download/<ver>/headless/linux64
# Extracts to /opt/factorio/bin/x64/factorio (includes expansion mod data).
RUN curl -fsSL "https://factorio.com/get-download/${FACTORIO_VERSION}/headless/linux64" \
      -o /tmp/factorio-headless.tar.xz \
  && tar -xJf /tmp/factorio-headless.tar.xz -C /opt \
  && rm /tmp/factorio-headless.tar.xz \
  && test -x /opt/factorio/bin/x64/factorio

COPY entrypoint.sh /usr/local/bin/factogent-entrypoint.sh
COPY server-settings.template.json /opt/factorio/server-settings.template.json
RUN chmod 755 /usr/local/bin/factogent-entrypoint.sh

VOLUME ["/factorio/data"]
EXPOSE 34197/udp 27015/tcp

ENTRYPOINT ["/usr/local/bin/factogent-entrypoint.sh"]
