#!/usr/bin/env bash
# Registry lookups that tell "not found" apart from every other failure.
# Treating an auth error, 5xx or rate limit as "absent" would let a workflow
# overwrite a published chart or move a release image tag, since ghcr tags
# are mutable. Source this file; each function returns 0 = present,
# 1 = absent, and fails the step (exit 2 from the caller's shell) on errors.
#
# Call as `x=$(fn ...) && rc=0 || rc=$?` -- an `exit` inside $(...) only
# leaves the subshell, so the caller must check for rc 2 itself.

# Prints the manifest (index) digest of an image ref.
image_digest() {
  local out
  if out=$(docker buildx imagetools inspect "$1" --format '{{json .Manifest}}' 2>&1); then
    jq -r .digest <<<"$out"
    return 0
  fi
  if grep -q ': not found' <<<"$out"; then
    return 1
  fi
  echo "::error::looking up image $1 failed: $out" >&2
  return 2
}

# chart_present <oci-repo>/<name> <version>
chart_present() {
  local out
  if out=$(helm show chart "$1" --version "$2" 2>&1); then
    return 0
  fi
  if grep -q ': not found' <<<"$out"; then
    return 1
  fi
  echo "::error::looking up chart $1:$2 failed: $out" >&2
  return 2
}

# chart_push <chart.tgz> <oci-repo>
# helm push uploads the manifest by digest, then tags it in a second request.
# ghcr.io sometimes answers that tag request with "not found" for the manifest
# it accepted a moment earlier: the push fails and leaves the chart uploaded
# but untagged. Pushing again is safe -- blobs and manifest are
# content-addressed and already there, so only the tag gets written -- so that
# one error is retried. Any other failure returns at once, like the lookups.
chart_push() {
  local attempt out max=4
  for ((attempt = 1; attempt <= max; attempt++)); do
    if out=$(helm push "$1" "$2" 2>&1); then
      echo "$out"
      return 0
    fi
    echo "$out" >&2
    if ! grep -q 'failed to perform "Tag" on destination: .*: not found' <<<"$out" \
      || ((attempt == max)); then
      return 1
    fi
    echo "::warning::helm push $1: registry did not find the manifest it just accepted; retrying (attempt $((attempt + 1)) of ${max})" >&2
    sleep $((attempt * 5))
  done
}
