# Multi-Stage Dockerfile for Akkoma OTP Release
# Downloads pre-built OTP release and creates a minimal runtime image
#
# Build arguments:
#   AKKOMA_VERSION: Release version to download (stable, develop, or version tag) - default: stable
#     CI always passes the chart's appVersion (vX.Y.Z); for those the build
#     also checks the downloaded release reports that version.
#   AKKOMA_PINNED_*: see the downloader stage -- for a release upstream only
#     published under a floating path, pinned by SHA-256.
#
# Build command:
#   docker build -t akkoma:latest .
#   docker build -t akkoma:stable --build-arg AKKOMA_VERSION=stable .
#
# Multi-arch build:
#   docker buildx build --platform linux/amd64,linux/arm64 -t akkoma:latest .
#
# Expected characteristics:
#   - Build time: 1-2 minutes (download only)
#   - Image size: ~374MB uncompressed (~91MB compressed)
#   - Architecture: amd64, arm64

# ============================================================================
# Stage 1: Downloader - Download pre-built OTP release
# ============================================================================
# Base image pinned by digest (both stages), so the image only changes when
# this line changes: Renovate opens a PR when alpine:3.24 is rebuilt (e.g.
# for security fixes). A digest bump rebuilds the image under the same Akkoma
# version -- see "Base image updates" in CLAUDE.md for releasing it.
FROM alpine:3.24@sha256:294b683cb724975bec92580e1e685676bd4b50bda910ddb8c51d4cabeaec77e6 AS downloader

# Install download dependencies
RUN apk add --no-cache \
    curl \
    unzip

# Set build-time arguments
ARG AKKOMA_VERSION=stable
ARG TARGETARCH

# Pinned release archive. Building AKKOMA_PINNED_VERSION downloads from
# AKKOMA_PINNED_PATH and fails unless each archive matches its recorded
# SHA-256 and reports exactly AKKOMA_PINNED_REPORTS, so the build stays
# immutable: if upstream replaces an archive (it overwrites the floating
# stable/ path, sometimes the only place a release is published), the build
# breaks instead of silently changing. Other versions download from
# <AKKOMA_VERSION>/ with only a version-prefix check.
#
# These ARGs, the "Pinned:" line and appVersion are rewritten by
# .github/scripts/akkoma-upstream.py, which Kargo's akkoma-upstream Stage
# dispatches for each new upstream tag; it verifies that a stable/ archive
# embeds the tag's commit, since its version string can lag (v3.20.3's
# archives report 3.20.1).
# Pinned: v3.20.3 (tag commit 5f851fac), from stable/, reports 3.20.1-0-g5f851fa--stable-.
ARG AKKOMA_PINNED_VERSION=v3.20.3
ARG AKKOMA_PINNED_PATH=stable
ARG AKKOMA_PINNED_REPORTS=3.20.1-0-g5f851fa--stable-
ARG AKKOMA_PINNED_SHA256_AMD64=8185eb7f4043a3895aadbcd0c1daa6df7c62af7448d2c1005a5f08bf2456ee5b
ARG AKKOMA_PINNED_SHA256_ARM64=e96289cbb7706dfe01592df37b11df5a67950261bc215817aecc76d76fe3e0c8

WORKDIR /tmp

# Select the correct flavour based on target architecture
# amd64 -> amd64-musl, arm64 -> arm64-musl
RUN set -e; \
    AKKOMA_FLAVOUR="${TARGETARCH}-musl"; \
    path="${AKKOMA_VERSION}"; sha=""; \
    if [ "${AKKOMA_VERSION}" = "${AKKOMA_PINNED_VERSION}" ]; then \
        path="${AKKOMA_PINNED_PATH}"; \
        case "${TARGETARCH}" in \
            amd64) sha="${AKKOMA_PINNED_SHA256_AMD64}" ;; \
            arm64) sha="${AKKOMA_PINNED_SHA256_ARM64}" ;; \
            *) echo "ERROR: no pinned checksum for ${TARGETARCH}"; exit 1 ;; \
        esac; \
    fi; \
    echo "Downloading Akkoma ${AKKOMA_VERSION} (${AKKOMA_FLAVOUR}) from ${path}/..."; \
    curl -f -L --retry 3 --retry-delay 5 --max-time 300 \
        "https://akkoma-updates.s3-website.fr-par.scw.cloud/${path}/akkoma-${AKKOMA_FLAVOUR}.zip" \
        -o akkoma.zip; \
    if [ -n "${sha}" ]; then \
        echo "${sha}  akkoma.zip" | sha256sum -c - \
            || { echo "ERROR: ${path}/akkoma-${AKKOMA_FLAVOUR}.zip no longer matches the pinned SHA-256 for ${AKKOMA_VERSION}"; exit 1; }; \
    fi; \
    unzip -q akkoma.zip || { echo "ERROR: Failed to extract release archive"; exit 1; }; \
    rm akkoma.zip; \
    got="$(cut -d' ' -f2 release/releases/start_erl.data)"; \
    if [ -n "${sha}" ]; then \
        [ "${got}" = "${AKKOMA_PINNED_REPORTS}" ] \
            || { echo "ERROR: archive reports Akkoma ${got}, expected ${AKKOMA_PINNED_REPORTS}"; exit 1; }; \
        echo "Release reports ${got} (pinned)"; \
    else \
        case "${AKKOMA_VERSION}" in \
            v[0-9]*) \
                want="${AKKOMA_VERSION#v}"; \
                case "${got}" in \
                    "${want}"|"${want}"-*|"${want}"+*) echo "Release reports ${got}" ;; \
                    *) echo "ERROR: archive reports Akkoma ${got}, expected ${want}"; exit 1 ;; \
                esac ;; \
        esac; \
    fi

# Verify the release structure and binary executability
RUN test -d /tmp/release || \
        (echo "ERROR: Release directory not found" && \
         echo "Contents of /tmp:" && \
         ls -la /tmp && \
         exit 1) && \
    test -f /tmp/release/bin/pleroma || \
        (echo "ERROR: pleroma binary not found at /tmp/release/bin/pleroma" && \
         echo "Contents of /tmp/release:" && \
         ls -la /tmp/release && \
         exit 1) && \
    test -x /tmp/release/bin/pleroma || \
        (echo "ERROR: pleroma binary is not executable" && \
         ls -l /tmp/release/bin/pleroma && \
         exit 1)

# ============================================================================
# Stage 2: Runtime - Minimal Alpine-based image
# ============================================================================
FROM alpine:3.24@sha256:294b683cb724975bec92580e1e685676bd4b50bda910ddb8c51d4cabeaec77e6

# Install runtime dependencies
# Based on: https://docs.akkoma.dev/stable/installation/otp_en/
RUN apk add --no-cache \
    ncurses-libs \
    postgresql-client \
    imagemagick \
    ffmpeg \
    exiftool \
    libmagic \
    file \
    ca-certificates \
    openssl

# Create akkoma user and group (UID/GID 10001, outside the 0-10000 range
# some hardening scanners flag as reserved/host-collision-prone)
# Running as non-root user for security
RUN addgroup -g 10001 akkoma && \
    adduser -D -u 10001 -G akkoma akkoma

# Copy OTP release from downloader stage
COPY --from=downloader --chown=akkoma:akkoma \
    /tmp/release /opt/akkoma

# Set working directory
WORKDIR /opt/akkoma

# Switch to non-root user
USER akkoma

# Expose application port
EXPOSE 4000

# Start Akkoma application
# Note: Kubernetes will manage health probes - no HEALTHCHECK directive
CMD ["./bin/pleroma", "start"]
