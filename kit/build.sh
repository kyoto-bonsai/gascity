#!/bin/bash
# build.sh TUPLE : the dolt program at both commits, and the test program of go/store/nbs at the head, for one system.
# Uses the compilers and flags of the project's own release script (kit/in.sh); its packing steps are left out.
set -euo pipefail
K=$(cd "$(dirname "$0")" && pwd); T=$1; mkdir -p /tmp/out /tmp/src
for r in "base a87c30cee89805e6d272416f95df46d34fa648d5" "head 7abe0905e1f517aa58f82dcb1d2533a7c4c5a3b0"; do
  s=${r% *}; c=${r#* }; d=/tmp/src/$s
  git init -q "$d"; git -C "$d" fetch -q --depth 1 https://github.com/dolthub/dolt "$c"; git -C "$d" checkout -q FETCH_HEAD
  [ "$(git -C "$d" rev-parse HEAD)" = "$c" ]; echo "$s commit $c tree $(git -C "$d" rev-parse 'HEAD^{tree}'), changed files before the build: $(git -C "$d" status --short | wc -l)"
done
cmp /tmp/src/base/go/utils/publishrelease/buildindocker.sh /tmp/src/head/go/utils/publishrelease/buildindocker.sh && echo "the release script is the same at both commits"
docker run --rm -e T="$T" -v "$K:/kit:ro" -v /tmp/src/base/go:/src/base -v /tmp/src/head/go:/src/head -v /tmp/out:/out mirror.gcr.io/library/golang@sha256:af1bfc2614ebb1dbd31af514b78740fd678850e76498762b425ecee4c5c6ea80 bash /kit/in.sh
sudo chown -R "$(id -u):$(id -g)" /tmp/out /tmp/src
for s in base head; do echo "$s changed files after the build: $(git -C /tmp/src/$s status --short | wc -l)"; git -C /tmp/src/$s status --short | head -5; done
cd /tmp/out; sha256sum base/* head/* | tee SHA256SUMS; ls -l base head
if [ "$T" = linux-amd64 ]; then
  export HOME=/tmp/home DOLT_DISABLE_EVENT_FLUSH=true; mkdir -p "$HOME"
  for s in base head; do echo "$s: $(./$s/dolt version | head -1)"; file "$s/dolt" || true; done; ./head/nbs.test -test.list '^TestFileManifest'
fi
