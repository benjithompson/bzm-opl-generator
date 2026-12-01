#!/usr/bin/env bash
# Runs a test folder in BlazeMeter's engine image the way an engine runs it:
# every file copied flat into /tmp/artifacts, then bzt on the YAML.
#
# usage: tools/engine-check.sh <test-folder> [yaml-file] [bzt options...]
#   tools/engine-check.sh examples/locust
#   tools/engine-check.sh my-test test.yml -o execution.0.hold-for=30s
#
# BZM_ENGINE_IMAGE selects another engine release. The image is about 3.5 GB
# and is built for amd64; on Apple silicon Docker runs it under emulation.
set -euo pipefail

image="${BZM_ENGINE_IMAGE:-gcr.io/verdant-bulwark-278/blazemeter/v4:2.4.540-reduced}"
folder="$(cd "${1:?usage: engine-check.sh <test-folder> [yaml-file] [bzt options...]}" && pwd)"
shift
yaml="${1:-test.yml}"
[ $# -gt 0 ] && shift
tools="$(cd "$(dirname "$0")" && pwd)"
tmp="${TMPDIR:-/tmp}"
out="$(mktemp -d "${tmp%/}/engine-check.XXXXXX")"
chmod 777 "$out"

set +e
docker run --rm --platform linux/amd64 --user 1337:0 --shm-size 1g \
  -v "$folder:/tmp/test:ro" \
  -v "$tools/engine-local.yml:/tmp/engine-local.yml:ro" \
  -v "$out:/tmp/out" \
  --entrypoint /bin/bash "$image" -c '
    source /etc/profile.d/bzt_playwright.sh    # the engine launcher reads this file
    mkdir -p /tmp/artifacts/admin && cp -r /tmp/test/. /tmp/artifacts/ && cd /tmp/artifacts
    bzt "$@" /tmp/engine-local.yml; rc=$?
    cp -r /tmp/artifacts/. /tmp/out/ 2>/dev/null
    exit $rc' bash "$yaml" "$@"
rc=$?
set -e

echo "Artifacts: $out (bzt.log, effective.yml, tool logs)"
case $rc in
  0) echo "Taurus exit code 0: the test ran." ;;
  1) echo "Taurus exit code 1: an error. Read $out/bzt.log." ;;
  2|3) echo "Taurus exit code $rc: stopped or failed a pass/fail criterion." ;;
  *) echo "Exit code $rc: docker or the shell failed before or around bzt." ;;
esac
exit "$rc"
