# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- Release image tags are now `<appVersion>-<n>` (e.g. `v3.20.3-1`) and never move. A release reuses the latest revision when it holds the same image and otherwise creates the next one, so a base image or Dockerfile change under the same Akkoma version gets a new tag instead of overwriting the old one. The `overwrite-image-tag` input to `release.yml` is gone. Release charts pin `image.tag` to the revision; `appVersion` stays the plain Akkoma version. Existing bare `vX.Y.Z` tags are untouched.
- Akkoma v3.20.1 → v3.20.3 (`appVersion`), which includes an upstream LDAP authentication fix. The image is built from upstream's `v3.20.3/` tag build, whose archives report `3.20.1-v3-20-3`. Upstream overwrote the v3.20.1 build in `stable/` on 2026-12-12 and never published a `v3.20.1/`, so v3.20.1 can no longer be built; images already published for it are unaffected.
- The image now always downloads Akkoma from upstream's versioned path, `<appVersion>/`, never from the floating `stable/` path, and checks that the archive reports that version (accepting the `-vX-Y-Z` form). The SHA-256 pin for `stable/`-only releases is gone. Renovate now proposes Akkoma bumps from akkoma.dev's tags.

### Added

- Every resource now carries the standard `app.kubernetes.io/part-of: akkoma` label. It is not a selector label, so upgrades are unaffected.
- `revisionHistoryLimit` (default `10`, the Kubernetes default) sets how many old ReplicaSets the Akkoma Deployment keeps for rollback.

### Fixed

- The `kubectl` commands in the install notes (`NOTES.txt`) now pass `-n <release namespace>`, so they work when the chart isn't installed into the current namespace.
- Akkoma no longer gets OOM-killed at startup on nodes with a very high open-file limit (containerd 2.x with a newer kernel, e.g. Ubuntu 26.04). The server, `db-migrate` and media-prune containers now lower the soft open-file limit to `akkoma.erlMaxPorts` (default 65536) before starting Akkoma. Its native helpers sized their memory from that limit: about 512 MiB each at the 2^31 limit, 3.5 GiB in total, against 300 MB with the cap. The server container now sets `command`, so an image's own `CMD` is no longer used.

## [0.8.2] - 2026-10-02

### Added

- `image.digest` (optional, `sha256:<64 hex>`). When set, the Akkoma image is referenced as `repository:tag@digest` in the server, `db-migrate` and `media-prune` containers. That pins the exact image even if the tag later moves. Moving `vX.Y.Z` after a base-image rebuild otherwise left nodes running their cached old image under `pullPolicy: IfNotPresent`. Kargo sets it from the Freight's digest, so each stage runs the image its Freight recorded. Rendering is unchanged when it's empty; a malformed value fails the render.

## [0.8.1] - 2026-10-02

### Changed

- The Dockerfile pins the `alpine:3.24` base image by digest in both stages, so Renovate opens a PR whenever Alpine republishes `3.24` (e.g. with security fixes). Before, content-addressed images were only rebuilt when the Dockerfile or Akkoma version changed, so Alpine fixes never reached them. Merging a digest bump rebuilds the image under the same Akkoma version; its release gets the next image revision (see CLAUDE.md).

## [0.8.0] - 2026-10-02

### Changed

- Bundled Garage upgraded from `v1.3.1` to `v2.4.1`. Garage v2 reworked its admin API, so the `garage-setup` Job now uses the `/v2/` endpoints; the `/v1/` ones are deprecated and only translated internally. Existing v1 installs upgrade in place: on restart Garage migrates its metadata, and the Job reuses the existing key and bucket (tested v1.3.1 → v2.4.1 on the same volumes). Upstream recommends a metadata snapshot before upgrading. See the Garage section of the README.
- Garage's liveness and readiness probes are now TCP checks on the admin port. Since Garage v2, `/health` returns 503 until a layout exists. An HTTP readiness probe would keep the pod out of its Service, so the setup Job, which assigns the layout through that Service, could never reach it.

### Fixed

- The `garage-setup` Job runs on every install, upgrade and Argo CD sync. When the `akkoma` key already existed, it read the key back without `showSecretKey` and stored an **empty secret access key** in Akkoma's S3 Secret, which broke media uploads after the next pod restart. It now requests the secret and fails rather than store empty credentials.
- The `garage-setup` Job only restarted Akkoma after *creating* the S3 Secret. An attempt that created it and then failed left later retries on the update path, so Akkoma never picked up its credentials. It now restarts Akkoma whenever the stored credentials change.
- The `garage-setup` Job builds the Secret's JSON from base64 that BusyBox wraps at 76 columns. Line breaks are now stripped, and failed Kubernetes API calls print the API's response instead of failing silently with curl exit code 22.

## [0.7.3] - 2026-10-02

### Changed

- Fixed comment indentation under `ingress.annotations` in `values.yaml`. No functional change.

## [0.7.2] - 2026-10-02

### Changed

- Bumped `appVersion` to `v3.20.1` (upstream "2026.09 security release": updated `mint`, Masto API account `verified_at` fix, field-URL verification fixes). No update notes or migrations upstream; no chart-side changes needed. Upstream published this release's build only under the floating `stable` path, so the Dockerfile downloads it from there and pins each architecture's archive by SHA-256. The build fails if upstream replaces the archive. Any `vX.Y.Z` build now also checks that the downloaded release reports that version.

## [0.7.1] - 2026-10-02

### Fixed

- Akkoma's Erlang VM was OOM-killed at boot on nodes whose container runtime sets a huge open-file limit, such as containerd 2.x and recent kind node images (`kindest/node` v1.37), where `ulimit -n` is about 1e9. The VM sizes its port table from that limit. The server, `db-migrate` and `media-prune` containers now set `ERL_MAX_PORTS` from the new `akkoma.erlMaxPorts` value (default `65536`; `""` leaves it unset). Reproduced under a 2 GiB memory limit: with `nofile=1073741816` the VM is killed; with `ERL_MAX_PORTS=65536` it starts.

## [0.7.0] - 2026-10-01

### Changed

- Per-commit image tags now include the UTC commit timestamp: `main-<ts>-<sha8>` on `main` and `<branch-slug>-<ts>-<sha8>` for PRs, replacing `main-<sha8>`. Images reused through content addressing share a build time, so Kargo could not order them by build date. With the timestamp in the tag they sort in commit order, and dev chart versions (`0.0.0-main.<ts>.g<sha8>`) use the same timestamp.

## [0.6.3] - 2026-10-01

### Changed

- Releases are no longer cut by pushing a `chart-v*` tag. `release.yml` is now `workflow_dispatch`-only (normally triggered by Kargo, or `gh workflow run release.yml -f sha=<commit> -f version=X.Y.Z`); it tags the commit `chart-vX.Y.Z` itself. The release version is supplied at release time; `version` in `Chart.yaml` is no longer bumped per change.
- The image's `vX.Y.Z` (Akkoma `appVersion`) tag is now created only when a chart release pins it, by re-tagging the already-built `main-<sha8>` image, and is write-once. Every build on `main` is tagged `main-<sha8>`, `main` and `latest`; same-repo PRs are now pushed as `<branch-slug>-<sha8>` and `<branch-slug>`. Images are reused by content (`inputs-<hash>` of the Dockerfile + Akkoma version) rather than rebuilt on every commit, so chart-only changes keep the same image digest.
- Every commit on `main` publishes a dev chart `0.0.0-main.<timestamp>.g<sha8>` pinning its `main-<sha8>` image. These are prereleases, so `helm install` / `helm pull` without `--version` (or with any constraint lacking a prerelease part, e.g. `>=0.6.0`) never selects them.

## [0.6.2] - 2026-08-26

### Added

- `postgresql.persistence.enabled`, `storage.uploads.persistence.enabled`, `storage.frontends.persistence.enabled` (all default `true`, preserving existing behavior). Set any to `false` to use an `emptyDir` instead of a PVC for that volume -- for clusters with no CSI driver / default StorageClass, where a PVC would otherwise stay `Pending` forever (`FailedScheduling: pod has unbound immediate PersistentVolumeClaims`). Data in that volume is lost on every pod restart or reschedule; appropriate for a demo/ephemeral instance, not one you want to keep. Only the bundled PostgreSQL StatefulSet path respects `postgresql.persistence.enabled` -- ignored when `postgresql.external.enabled` or `postgresql.cnpg.enabled` is true, both of which manage their own storage.

## [0.6.1] - 2026-08-10

### Changed

- Bumped `appVersion` to `v3.20.0` (upstream "2026.08 – Searching for Rubies" release) to match the version now resolved from `stable`. No functional chart changes. Checked upstream's `CHANGELOG.md` for the v3.19.0→v3.20.0 diff: the only update note is a conditional RUM full-text-search index migration that only applies to instances with a non-default RUM index config, which this chart doesn't set — no chart-side changes needed.

## [0.6.0] - 2026-08-10

Minor version bump rather than a patch — `garage.enabled: true` was completely
non-functional before this release (the container couldn't even boot), so this
is the first release where the feature actually works, not just a routine
dependency bump.

### Changed

- Bumped bundled `dxflrs/garage` image tag from `v1.0.1` to `v1.3.1` (same major version, no breaking changes). Chart version bump only to satisfy `ct lint`'s version-bump check.

### Fixed

- **The bundled `garage` subchart's container could never start, and `garage.enabled: true` could never finish setup, in any version — seven stacked bugs.** None of these were ever caught because `ct install` had never exercised `garage.enabled` before this release (see the CI fixes below).
  1. Garage's binary defaults to reading its config from `/etc/garage.toml` (confirmed via `garage --help` on both `v1.0.1` and `v1.3.1`), but the StatefulSet mounts the chart's ConfigMap at `/etc/garage/garage.toml` and never told the binary to look there — it crashed immediately on every boot with `IO error: No such file or directory`. Added `GARAGE_CONFIG_FILE=/etc/garage/garage.toml` to the container env.
  2. The checked-in `garage.toml` template nested `bind_addr`/`secret_file` under an `[rpc]` table, but Garage's actual schema (confirmed against the upstream configuration reference) expects `rpc_bind_addr`/`rpc_secret_file` as top-level keys, not a nested table — Garage rejected the config with `missing field rpc_bind_addr`. Fixed the template to match Garage's real schema.
  3. The `secrets` volume (holding the RPC secret and admin token) had no `defaultMode`, so Kubernetes mounted it at the default `0644`. Added `defaultMode: 0400` — but the StatefulSet's `fsGroup: 1000` (needed so the non-root container can read the volume at all) forces group-read onto Secret-volume files regardless of `defaultMode`, so the file lands at `0440` no matter what. Garage refuses to start with `rpc-secret` looser than `0600` (`Error: File ... is world-readable!`, though the file has no "other" permissions at all — group-read alone trips Garage's check).
  4. Since `defaultMode` can't reach a strict `0600` under `fsGroup`, and the secret is already access-controlled by the Secret API/RBAC (not actually readable by other users/processes on the node), set `GARAGE_ALLOW_WORLD_READABLE_SECRETS=true` — Garage's own documented escape hatch for exactly this fsGroup-vs-permission-check conflict.
  5. The auto-generated `rpc-secret` used `randAlphaNum`, which produces mixed-case alphanumeric output, but Garage requires the RPC secret to be exactly 32 bytes of hex (`Error: Invalid RPC secret key: expected 32 bytes of random hex`). `garage.resolveSecret` now has a `"hex"` format mode (used only for `rpc-secret`) that hashes the random input with `sha256sum`, which always yields exactly 64 lowercase hex characters.
  6. `job-garage-setup`'s container runs `apk add --no-cache curl jq` at runtime to provision Garage's S3 credentials, but it was configured with both `runAsNonRoot`/`runAsUser: 1000` and `readOnlyRootFilesystem: true` — `apk` cannot install packages under either constraint, so the container crashed silently on every run (its own `> /dev/null 2>&1` swallowed the actual error). Now runs as root with a writable rootfs, scoped to this one short-lived post-install hook; `allowPrivilegeEscalation: false` and dropping all capabilities are kept.
  7. Once the container could actually run, cluster-layout assignment still failed: the script hardcoded `"capacity": 1` in the layout role, but Garage rejects capacities too small to divide into its fixed 256 partitions (`Internal error: The storage capacity of the cluster is too small`) — confirmed by exercising Garage's admin API directly against a local `v1.3.1` instance. `capacity` is now derived from `garage.persistence.data.size` (e.g. `10Gi` → `10737418240` bytes), verified end-to-end (including idempotent re-runs) against a live Garage instance before landing. The `layout/apply` call also now surfaces its response and HTTP status instead of failing silently under `curl -sf`, so any future admin-API surprise won't be a silent, contentless crash again.
- **`garage.enabled: true` installs could deadlock and never become Ready under `helm install --wait`** (and therefore under ArgoCD/Flux sync-wave health checks too). The akkoma Deployment reads S3 credentials from a Secret that's only created by `job-garage-setup`, a post-install hook — but Helm's `--wait` blocks the *entire install* on Deployment readiness before running post-install hooks at all, so the hook that would create the missing Secret could never run. The Deployment's S3 env vars are now `optional` when `garage.enabled`, so the pod can reach Ready without them, and `job-garage-setup` now triggers a rollout restart of the Deployment right after it provisions the real credentials, so they still get picked up automatically on first install. This was never caught before because `ct install` had never gotten this far (see the CI fixes below) — this specific scenario had never actually been exercised.

- `Chart Testing (ct)` CI job's `ct install` step ran against `charts/akkoma/ci/cnpg-*.yaml` (which enable a CloudNativePG `Cluster` resource) without ever installing the CNPG operator/CRDs into the ephemeral kind cluster, so any PR touching `charts/akkoma/` would fail with "no matches for kind Cluster in version postgresql.cnpg.io/v1". Added a step installing the CNPG operator (pinned to `v1.30.0` via its GitHub release asset) before the install step.
- `charts/akkoma/ci/external-db-values.yaml` simulates a pre-existing external database and references a `pg-password` secret that's expected to already exist out-of-band, but the CI job never created it, and the scenario's `postgres.example.com` host doesn't resolve to anything in the ephemeral kind cluster either — both issues were previously masked by the CNPG gap above, since the job never got far enough to hit them. `ct install` now runs against a fixed `ct-akkoma` namespace (via `--namespace`) pre-seeded with the secret and a real throwaway `postgres:15-alpine` instance (with the extensions Akkoma requires), and the install's `--helm-extra-set-args` overrides `postgresql.external.host` to point at it — the checked-in values file itself is untouched.
- `charts/akkoma/ci/external-secrets-values.yaml` simulates a pre-existing, externally-managed app secret (`my-akkoma-secrets`) that the CI job never created either — same class of bug as the two above, masked until the job got this far. Now pre-seeded in the `ct-akkoma` namespace alongside the other fixtures.
- `charts/akkoma/ci/full-values.yaml` and `metrics-values.yaml` enable `metrics.serviceMonitor`, which renders a `ServiceMonitor` (`monitoring.coreos.com/v1`), but that CRD was never installed either — same "no matches for kind" failure mode as the CNPG gap, masked until now. Installed just the `ServiceMonitor` CRD (pinned to prometheus-operator `v0.93.0`); the full operator/controller isn't needed since nothing needs to reconcile the resource for the install to succeed.

## [0.5.0] - 2026-08-06

Minor version bump rather than a patch, despite most of this being scan
remediation — the UID renumbering below is a breaking change for existing
installations.

### Fixed

- Resolved all 35 open Trivy/CodeQL security-scanning alerts (`charts/security/code-scanning`):
  - `postgresql-statefulset.yaml`'s container had no container-level `securityContext` at all. Added `allowPrivilegeEscalation: false`, `capabilities: {drop: [ALL]}`, and `readOnlyRootFilesystem: true` (with new `tmp`/`run-postgresql` emptyDir mounts for the paths Postgres needs writable), matching the pattern already used elsewhere in the chart. Verified locally against the real `postgres:15-alpine` image before committing.
  - Added resource requests/limits to the three `deployment.yaml` init containers (`wait-for-db`, `db-migrate`, `install-frontends`), which previously had none, via new `initContainerResources.*` values. `db-migrate` is sized close to the main container's own footprint (1Gi/2Gi memory), not a lightweight-script allocation — it boots the identical BEAM/OTP release just to run `pleroma_ctl migrate`, so under-sizing it risks OOMKill on release boot alone. Added a CPU limit to `postgresql.resources` (unlike the main `akkoma` container, there's no BEAM-scheduler reason to omit one for Postgres).
  - Suppressed genuine false positives via `.trivyignore`, each with a documented reason: `configmap-akkoma.yaml`'s "ConfigMap with secrets"/"sensitive content" findings (a mix of `System.get_env(...)` references — env var names, not values — and non-sensitive fields like the admin contact email and the `prod.secret.exs` filename matching on the word "secret"; none of it is real secret material), and "workloads in the default namespace" (a scan-harness artifact — CI's chart rendering doesn't set a namespace; real deployments never target `default`).
  - Added `trivy.yaml`/`trivy-data/ksv0125.yaml` declaring `ghcr.io` a trusted registry for the "restrict container images to trusted registries" check. Verified against Trivy's own Rego source that bare Docker Hub images (`postgres:15-alpine`, `alpine:3.23`) were never actually the trigger — the check exempts registry-unqualified image references entirely; the real hit was this chart's own `ghcr.io/adamancini/akkoma` image, since Trivy's default trusted list only covers Azure/ECR/GCR.
  - Also suppressed (with justification) the sole remaining `CPU not limited` finding on the main `akkoma` container, which deliberately has no CPU limit (see `values.yaml`'s `resources` comment) for BEAM scheduler bursting.

### Changed

- **Renumbered the container UID/GID from 1000/999 to 10001** for both the Akkoma app (Dockerfile's `akkoma` user) and the bundled PostgreSQL StatefulSet, resolving the "runs with UID/GID <= 10000" findings. Verified locally that `postgres:15-alpine` initializes and runs cleanly under an overridden UID.
  - **Upgrade note:** if you have an *existing* installation with PGDATA already on disk (owned by UID 999 under default 0700 permissions), a fresh UID 10001 won't be able to read those files. Override `postgresql.podSecurityContext` back to UID/GID 999, or migrate ownership of the PVC's data, before upgrading. New installations are unaffected.

## [0.4.8] - 2026-08-06

### Fixed

- 0.4.7's fix resolved the upstream Akkoma `stable` alias once per build and used that to tag the image, but still built the image itself against the literal `stable` alias — and `stable` is a moving pointer, not an immutable release: it can advance to a new unreleased commit under the same version number (`git describe` output like `3.19.0-N-g<sha>`) between separate CI runs, so the pushed tag was not guaranteed to match the image contents, and two builds of the same nominal version were not reproducible.
- `build-image.yml` no longer resolves anything from the network. It now reads the pinned `appVersion` directly out of `charts/akkoma/Chart.yaml` and passes that exact string as the `AKKOMA_VERSION` build-arg, which resolves to an immutable, version-specific path upstream (confirmed present for both current and historical releases, e.g. `v3.17.0`, `v3.19.0`). The same value is used as the image tag. Every build of a given commit now downloads the same bits, and bumping the Akkoma version is now a deliberate, visible change to `appVersion` rather than something that can silently drift on an ordinary `main` rebuild.
- No functional chart changes; `appVersion` remains `v3.19.0`.
- Stopped tagging the container image with the chart's own SemVer (`0.4.x`, `0.4`, `0`) at all, and stopped triggering image builds off `v<chart-semver>` git tags. The chart and the image now release independently: `chart-v<semver>` alone triggers the chart release, and the image builds/tags automatically off `appVersion` whenever `Dockerfile`/`Chart.yaml`/the workflow changes on `main`. `ghcr.io/adamancini/akkoma`'s tags now only ever represent the Akkoma version running in the container, eliminating any future risk of the two version numbers colliding in the same tag namespace.

## [0.4.7] - 2026-08-06

### Fixed

- `image.tag` defaults to `Chart.AppVersion`, but no build ever pushed a tag matching that version — only tags matching the chart's own release version (e.g. `0.4.6`) were built. A one-off manual push had filled the gap for `v3.17.0` but was amd64-only, so `helm install` with default values failed to pull on arm64 (e.g. Apple Silicon).
- `build-image.yml` now resolves the current `stable` version once per run and builds against that pinned version (rather than the floating `stable` alias) for both platforms, pushing an additional multi-arch tag matching it — so `image.tag`'s default always points at a real, multi-arch image, and the pushed tag can't drift from what the image actually contains.
- Bumped `appVersion` to `v3.19.0` to match the version now resolved from `stable`.

## [0.4.6] - 2026-06-30

### Changed

- Release to test CD pipeline; no functional chart changes.

## [0.4.5] - 2026-06-21

### Changed

- Release to verify ArgoCD automated sync picks up new chart versions; no functional chart changes.

## [0.4.4] - 2026-06-21

### Added

- GitOps-safe secret management. Every generated secret now resolves with the precedence **explicit value > existing in-cluster value > random**, so values stay stable under `helm template`/ArgoCD where Helm's `lookup` is unavailable:
  - `postgresql.password` / `postgresql.existingSecret` / `postgresql.existingSecretPasswordKey` for the bundled PostgreSQL StatefulSet
  - `secrets.secretKeyBase` / `secrets.signingSalt` / `secrets.releaseCookie` for the Akkoma application secrets
  - `garage.adminToken` / `garage.rpcSecret` / `garage.existingSecret` for the Garage subchart

### Fixed

- Bundled PostgreSQL StatefulSet now references the password Secret via the `akkoma.postgresql.secretName`/`passwordKey` helpers, so `postgresql.existingSecret` and a custom password key wire through to Postgres itself.
- Random secrets are no longer regenerated on every render under GitOps tooling when an explicit value or existing Secret is provided.

## [0.4.3] - 2026-06-21

### Changed

- Release to exercise the CD pipeline (image build + chart publish); no functional chart changes.

## [0.4.0] - 2026-02-09

### Added

- Application-level hardening options based on [Akkoma hardening guide](https://docs.akkoma.dev/stable/configuration/hardening/)
- Secure cookie flag (`hardening.secureCookieFlag`) for HTTPS-only cookies with `__Host-` prefix, enabled by default
- Separate upload domain support (`hardening.mediaBaseUrl`) for content isolation from user-uploaded media
- HTTP security headers (`hardening.httpSecurity`) with Strict-Transport-Security, Referrer-Policy, XSS protection, frame denial, CSP, and MIME sniffing prevention, enabled by default

## [0.3.1] - 2026-02-07

### Fixed

- Fix login/upload crash caused by Helm rendering `upload_limit` as scientific notation (`1.6e+07`), which Elixir parsed as a float instead of an integer, crashing Plug.Parsers.MULTIPART on `POST /oauth/token`

## [0.3.0] - 2026-02-07

### Added

- Frontend version override: parameterized `frontends.pleromaFe.ref`, `frontends.adminFe.ref`, and custom build URL support via `frontends.*.url`
- Grafana dashboard: opt-in ConfigMap (`metrics.grafana.enabled`) with upstream Akkoma dashboard and sidecar discovery labels
- Media pruning CronJob: scheduled `pleroma_ctl database prune_objects` via `mediaPruning.enabled` with configurable schedule, keep-followed, keep-threads, keep-non-public, limit, prune-orphaned-activities, and vacuum options
- CloudNativePG support: operator-managed PostgreSQL via CNPG Cluster CR (`postgresql.cnpg.enabled`) as an alternative to the bundled StatefulSet, with configurable instances, storage, PostgreSQL parameters, and backup settings

### Changed

- Bumped chart version from 0.2.3 to 0.3.0
- Extended CI test matrix with dedicated values files for frontend override, Grafana dashboard, media pruning, and CNPG configurations

## [0.2.3] - 2026-02-07

### Changed

- Use bare semver (e.g. `v0.2.3`) as GitHub Release title instead of tag name

## [0.2.2] - 2026-02-07

### Changed

- Bump Alpine base image from 3.19 to 3.23 (Dockerfile, init containers, garage-setup Job)

## [0.2.1] - 2026-02-07

### Fixed

- Disable tzdata autoupdate to prevent crashes on read-only root filesystem
- Fix release workflow git config not applying to gh-pages clone
- Scope yamllint to non-template files (Helm templates are not valid YAML)
- Add `security-events: write` permission for Trivy SARIF upload in CI

## [0.2.0] - 2026-02-07

### Added

- Read-only root filesystem (`readOnlyRootFilesystem: true`) for all containers
- tmpfs volume at `/tmp` (64Mi, memory-backed) for BEAM VM scratch space
- `RELEASE_TMP` and `ERL_CRASH_DUMP` environment variables for Elixir release compatibility
- Prometheus metrics support (`metrics.enabled`) with built-in Akkoma metrics endpoint
- ServiceMonitor resource for Prometheus Operator (`metrics.serviceMonitor.enabled`)
- Prometheus pod annotations for annotation-based discovery
- External S3 storage support (`storage.type: s3`) for AWS, Backblaze B2, Wasabi, Cloudflare R2
- S3 credentials via Kubernetes Secret (generated or existing)
- Garage S3-compatible object storage subchart (`garage.enabled`)
- Automated Garage setup Job (layout assignment, key creation, bucket provisioning)
- RBAC resources for Garage setup Job (namespace-scoped Secret management)
- CI test value files for all configuration modes (default, external-db, external-secrets, s3, metrics, garage, full)
- Multi-version Kubernetes schema validation in CI (1.28-1.31)
- Multi-architecture container image support (amd64 + arm64)
- QEMU setup in build workflow for cross-platform builds

### Changed

- `readOnlyRootFilesystem` flipped from `false` to `true` in default values
- All init containers now have `readOnlyRootFilesystem: true`
- `wait-for-db` init container now has explicit `readOnlyRootFilesystem: true`
- `install-frontends` init container now mounts tmpfs at `/tmp` for downloads
- Dockerfile now uses `TARGETARCH` for automatic architecture selection
- Updated GitHub Actions to latest versions (Helm v3.16.0, chart-testing v2.7.0, kind v1.10.0, build-push-action v6, scan-action v4, gh-release v2)
- CI now validates all `charts/akkoma/ci/*.yaml` value files during lint
- Kubeconform version bumped to v0.6.7

### Fixed

- Removed hardcoded `AKKOMA_FLAVOUR=amd64-musl` from Dockerfile (now derived from `TARGETARCH`)

## [0.1.0] - 2026-02-06

### Added

- Akkoma Deployment with OTP release container image (v3.17.0)
- Bundled PostgreSQL 15 StatefulSet with persistent storage
- Automatic database initialization (citext, pg_trgm, uuid-ossp extensions)
- Automatic database migration via init container
- Automatic frontend installation (Pleroma-FE and Admin-FE)
- Persistent storage for uploads (50Gi default) and frontends (5Gi default)
- Helm lookup-based secret generation (preserved across upgrades)
- External secrets support (Sealed Secrets, ESO, Vault)
- Separate secrets by scope (application vs database, least privilege)
- Ingress resource with TLS and cert-manager annotation support
- NetworkPolicy for Akkoma (ingress controller, DNS, PostgreSQL, federation)
- NetworkPolicy for PostgreSQL (Akkoma-only ingress, DNS egress)
- External PostgreSQL support
- Security-hardened containers (non-root UID 1000, seccomp RuntimeDefault, dropped capabilities)
- Startup probe (150s), liveness probe, readiness probe
- Recreate deployment strategy (single-instance pattern)
- No CPU limits (allows BEAM scheduler bursting)
- ConfigMap-based Elixir configuration with environment variable injection
- Admin-FE database configuration management (configurable_from_database)
- Progressive disclosure values.yaml structure

### Known Limitations

- Single replica only (Akkoma does not support horizontal scaling)
- Frontend versions pinned to "stable" (no version override)
- `helm template --dry-run` shows different secret values than actual install (expected Helm lookup behavior)
- Uninstall/reinstall requires deleting PostgreSQL PVC to avoid password mismatch

[0.4.0]: https://github.com/adamancini/akkoma-helm/releases/tag/chart-v0.4.0
[0.3.1]: https://github.com/adamancini/akkoma-helm/releases/tag/chart-v0.3.1
[0.3.0]: https://github.com/adamancini/akkoma-helm/releases/tag/chart-v0.3.0
[0.2.3]: https://github.com/adamancini/akkoma-helm/releases/tag/chart-v0.2.3
[0.2.2]: https://github.com/adamancini/akkoma-helm/releases/tag/chart-v0.2.2
[0.2.1]: https://github.com/adamancini/akkoma-helm/releases/tag/chart-v0.2.1
[0.2.0]: https://github.com/adamancini/akkoma-helm/releases/tag/chart-v0.2.0
[0.1.0]: https://github.com/adamancini/akkoma-helm/releases/tag/chart-v0.1.0
