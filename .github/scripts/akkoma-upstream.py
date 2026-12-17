#!/usr/bin/env python3
"""Check an upstream Akkoma release tag against the image's pinned build.

Usage: akkoma-upstream.py <tag> <commit>

Dispatched (through .github/workflows/akkoma-upstream.yml) by Kargo's
akkoma-upstream Stage with the tag and commit of a Freight from the
akkoma-upstream Warehouse, which watches AkkomaGang/akkoma's release tags.
Run from the repository root. Depending on how <tag> compares with
charts/akkoma/Chart.yaml's appVersion:

  newer  -> bump: find the tag's release archives, verify they are that
            tag's build, and rewrite the pin (Dockerfile ARGs), appVersion
            and CHANGELOG in the working tree. The workflow commits them.
  equal  -> verify: re-download the pinned archives and fail if upstream
            has replaced them, or if they aren't this tag's build.
  older  -> nothing to do.

Writes result=bump|verified|older to $GITHUB_OUTPUT and a report to
$GITHUB_STEP_SUMMARY when set. Exits non-zero on any failed check.

Where archives come from: upstream normally publishes <tag>/, but some
releases only ever appear under the floating stable/ path, which is
overwritten by the next release. An archive from <tag>/ must report the
tag's version; an archive from stable/ must embed the tag's commit
("...-g<sha>"), since its version string isn't reliable (v3.20.3's archives
report 3.20.1). Either way the pin records the exact SHA-256 and version
string, so the Dockerfile build fails if upstream later replaces them.
"""

import datetime
import hashlib
import os
import re
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile

BASE_URL = os.environ.get(
    "AKKOMA_BASE_URL", "https://akkoma-updates.s3-website.fr-par.scw.cloud"
)
ARCHES = ("amd64", "arm64")
DOCKERFILE = "Dockerfile"
CHART = "charts/akkoma/Chart.yaml"
CHANGELOG = "CHANGELOG.md"
PIN_ARGS = ("VERSION", "PATH", "REPORTS", "SHA256_AMD64", "SHA256_ARM64")


class CheckFailed(Exception):
    pass


def semver(tag):
    m = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", tag)
    if not m:
        raise CheckFailed(f"'{tag}' is not a vX.Y.Z tag")
    return tuple(int(x) for x in m.groups())


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def app_version():
    m = re.search(r'^appVersion:\s*"?([^"\s]+)"?\s*$', read(CHART), re.M)
    if not m:
        raise CheckFailed(f"no appVersion in {CHART}")
    return m.group(1)


def pinned():
    text = read(DOCKERFILE)
    pin = {}
    for key in PIN_ARGS:
        m = re.search(rf"^ARG AKKOMA_PINNED_{key}=(\S*)$", text, re.M)
        if not m:
            raise CheckFailed(f"no ARG AKKOMA_PINNED_{key} in {DOCKERFILE}")
        pin[key] = m.group(1)
    return pin


def fetch(path, arch, workdir):
    """Download one archive. Returns (sha256, reported version), or None
    when upstream has nothing at that path."""
    url = f"{BASE_URL}/{path}/akkoma-{arch}-musl.zip"
    dest = os.path.join(workdir, f"{path.replace('/', '_')}-{arch}.zip")
    try:
        with urllib.request.urlopen(url, timeout=300) as resp, open(dest, "wb") as out:
            digest = hashlib.sha256()
            while chunk := resp.read(1 << 20):
                digest.update(chunk)
                out.write(chunk)
    except urllib.error.HTTPError as e:
        if e.code in (403, 404):  # the bucket answers 404 (or 403) for missing keys
            return None
        raise
    with zipfile.ZipFile(dest) as z:
        reports = z.read("release/releases/start_erl.data").decode().split()[1]
    return digest.hexdigest(), reports


def embedded_commit(reports):
    m = re.search(r"-g([0-9a-f]{7,40})", reports)
    return m.group(1) if m else None


def matches_tag(path, tag, commit, reports):
    """Is an archive found at <path> the build of <tag>?"""
    if path == tag:
        want = tag[1:]
        return reports == want or reports.startswith((want + "-", want + "+"))
    g = embedded_commit(reports)
    return bool(g) and commit.startswith(g)


def locate(tag, commit, workdir):
    """Find the tag's archives: <tag>/ first, then stable/."""
    tried = []
    for path in (tag, "stable"):
        found = {arch: fetch(path, arch, workdir) for arch in ARCHES}
        if any(v is None for v in found.values()):
            tried.append(f"{path}/: not published")
            continue
        bad = {a: r for a, (_, r) in found.items() if not matches_tag(path, tag, commit, r)}
        if bad:
            tried.append(f"{path}/: archives report {sorted(set(bad.values()))}, not {tag} ({commit[:8]})")
            continue
        reports = {r for _, r in found.values()}
        if len(reports) != 1:
            raise CheckFailed(f"{path}/: amd64 and arm64 report different versions: {sorted(reports)}")
        return path, reports.pop(), {a: s for a, (s, _) in found.items()}
    raise CheckFailed(f"no release archives for {tag} yet; " + "; ".join(tried))


def apply_bump(tag, commit, path, reports, shas, previous):
    values = {
        "VERSION": tag,
        "PATH": path,
        "REPORTS": reports,
        "SHA256_AMD64": shas["amd64"],
        "SHA256_ARM64": shas["arm64"],
    }
    text = read(DOCKERFILE)
    for key, value in values.items():
        text = re.sub(rf"^ARG AKKOMA_PINNED_{key}=\S*$", f"ARG AKKOMA_PINNED_{key}={value}", text, flags=re.M)
    note = f"# Pinned: {tag} (tag commit {commit[:8]}), from {path}/, reports {reports}."
    text, n = re.subn(r"^# Pinned: .*$", note, text, flags=re.M)
    if n != 1:
        raise CheckFailed(f"expected one '# Pinned:' line in {DOCKERFILE}, found {n}")
    write(DOCKERFILE, text)

    chart, n = re.subn(r'^appVersion:.*$', f'appVersion: "{tag}"', read(CHART), flags=re.M)
    if n != 1:
        raise CheckFailed(f"expected one appVersion line in {CHART}")
    write(CHART, chart)

    entry = (
        f"- Akkoma {previous} → {tag} (`appVersion`), opened by Kargo's `akkoma-upstream` Stage. "
        f"Pinned from `{path}/` (tag commit `{commit[:8]}`); the archives report `{reports}`."
    )
    log = read(CHANGELOG)
    head, sep, rest = log.partition("## [Unreleased]\n")
    if not sep:
        raise CheckFailed(f"no '## [Unreleased]' section in {CHANGELOG}")
    unreleased, nxt, tail = rest.partition("\n## [")
    if "### Changed\n" in unreleased:
        unreleased = unreleased.replace("### Changed\n\n", f"### Changed\n\n{entry}\n", 1)
    else:
        unreleased = f"\n### Changed\n\n{entry}\n" + unreleased
    write(CHANGELOG, head + sep + unreleased + nxt + tail)


def main(argv):
    if len(argv) != 3:
        raise CheckFailed("usage: akkoma-upstream.py <tag> <commit>")
    tag, commit = argv[1], argv[2].lower()
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise CheckFailed(f"'{commit}' is not a full commit SHA")
    current = app_version()
    lines = [f"## Akkoma upstream {tag} ({commit[:8]})", "", f"Chart appVersion: {current}", ""]

    with tempfile.TemporaryDirectory() as workdir:
        if semver(tag) < semver(current):
            result = "older"
            lines.append(f"{tag} is older than {current}; nothing to do.")
        elif semver(tag) == semver(current):
            result = "verified"
            pin = pinned()
            if pin["VERSION"] != tag:
                raise CheckFailed(f"Dockerfile pins {pin['VERSION']}, but appVersion is {tag}")
            for arch in ARCHES:
                got = fetch(pin["PATH"], arch, workdir)
                if got is None:
                    raise CheckFailed(f"{pin['PATH']}/akkoma-{arch}-musl.zip is gone upstream; {tag} can no longer be rebuilt")
                sha, reports = got
                if sha != pin[f"SHA256_{arch.upper()}"] or reports != pin["REPORTS"]:
                    raise CheckFailed(
                        f"upstream replaced {pin['PATH']}/akkoma-{arch}-musl.zip: "
                        f"now sha256 {sha}, reports {reports}; pinned {pin[f'SHA256_{arch.upper()}']}, {pin['REPORTS']}"
                    )
                if not matches_tag(pin["PATH"], tag, commit, reports):
                    raise CheckFailed(f"pinned archive reports {reports}, which is not {tag} ({commit[:8]})")
                lines.append(f"- {arch}: `{sha}` matches the pin, reports `{reports}`")
            lines += ["", f"The pinned {tag} archives are unchanged upstream."]
        else:
            result = "bump"
            path, reports, shas = locate(tag, commit, workdir)
            apply_bump(tag, commit, path, reports, shas, current)
            lines += [
                f"Bumping {current} → {tag} from `{path}/` (reports `{reports}`):",
                "",
                *(f"- {a}: `{shas[a]}`" for a in ARCHES),
            ]

    lines += ["", f"Result: **{result}** ({datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d %H:%M} UTC)"]
    report = "\n".join(lines) + "\n"
    print(report)
    for var, text in (("GITHUB_OUTPUT", f"result={result}\n"), ("GITHUB_STEP_SUMMARY", report)):
        if os.environ.get(var):
            with open(os.environ[var], "a", encoding="utf-8") as f:
                f.write(text)


if __name__ == "__main__":
    try:
        main(sys.argv)
    except CheckFailed as e:
        msg = f"ERROR: {e}"
        print(msg, file=sys.stderr)
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
                f.write(msg + "\n")
        sys.exit(1)
