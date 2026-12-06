FROM python:3.12-slim

ARG SANDBOX_UID=1000
ARG SANDBOX_GID=1000

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        bash \
        coreutils \
        findutils \
        grep \
        sed \
        git \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --gid ${SANDBOX_GID} sandbox \
    && useradd \
        --uid ${SANDBOX_UID} \
        --gid ${SANDBOX_GID} \
        --create-home \
        --shell /bin/bash \
        sandbox

WORKDIR /workspace

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

USER sandbox