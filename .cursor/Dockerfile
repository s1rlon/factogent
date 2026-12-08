# Cloud Agent base image for factogent.
# Do NOT COPY application source — Cursor clones the repo onto the VM.
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
  && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    git \
    openssl \
    python3 \
    xz-utils \
  && rm -rf /var/lib/apt/lists/*

USER ubuntu
WORKDIR /home/ubuntu
