FROM postgres:19-bookworm@sha256:4883da92f5782327992f60b6ce96c4f20040c73bad8486cf8c40f9ed4c0b578b

LABEL org.opencontainers.image.title="kamerplanter-vectordb" \
      org.opencontainers.image.description="PostgreSQL with the pgvector extension storing Kamerplanter's embedding vectors for RAG knowledge retrieval" \
      org.opencontainers.image.source="https://github.com/nolte/kamerplanter" \
      org.opencontainers.image.vendor="Kamerplanter" \
      org.opencontainers.image.licenses="MIT"

# Install pgvector extension from source — build tools are purged after install.
#
# OPTFLAGS="" is load-bearing (v0.6.0 incident, 2026-12-26). pgvector's Makefile
# defaults to `-march=native`, which compiles for the CPU of the machine that
# builds the image. Built on a CI runner with AVX-512 and run on a node without
# it, every HNSW index build ends the backend with "signal 4: Illegal
# instruction"; PostgreSQL then restarts and the inference service never gets
# past its schema migration. The empty value is pgvector's own portable build.
# hadolint ignore=DL3003,DL3008,SC2086
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        build-essential \
        postgresql-server-dev-${PG_MAJOR} \
        git \
        ca-certificates && \
    git clone --branch v0.8.7 https://github.com/pgvector/pgvector.git /tmp/pgvector && \
    cd /tmp/pgvector && \
    make OPTFLAGS="" && \
    make OPTFLAGS="" install && \
    apt-get purge -y build-essential postgresql-server-dev-${PG_MAJOR} git && \
    apt-get autoremove -y && \
    rm -rf /tmp/pgvector /var/lib/apt/lists/*

# Run as the non-root postgres user (UID 999). The Kubernetes deployment sets
# runAsUser/runAsGroup/fsGroup:999 and PGDATA to a subdir; in Compose a fresh
# named volume inherits the image's 999-owned /var/lib/postgresql/data. A raw
# host bind mount would need a host-side chown to 999:999.
USER 999
