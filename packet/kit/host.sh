#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# host.sh debian|fedora: builds the image with network, then runs the sessions in a container without network
set -euo pipefail
[ "${GITHUB_ACTIONS:-}" = "true" ] && [ "${RUNNER_OS:-}" = "Linux" ] || { echo "refused: only on a hosted Linux runner" >&2; exit 1; }
case "${1:-}" in debian|fedora) D=$1 ;; *) echo "usage: host.sh debian|fedora" >&2; exit 64 ;; esac
[ ! -e out ] || { echo "refused: out already exists" >&2; exit 1; }
mkdir out out/box && chmod 0777 out/box
KIT="$(pwd -P)/packet/kit"; OUT="$(pwd -P)/out"; TAG="sugar39-$D:local"
RUNID="${GITHUB_RUN_ID:-0}-${GITHUB_RUN_ATTEMPT:-0}"
CAP=83886080
OWN=()
cleanup() {
  local c
  for c in "${OWN[@]}"; do
    if docker inspect "$c" >/dev/null 2>&1; then docker rm -f "$c" >/dev/null 2>&1 || true; echo "cleanup_container=$c" >>out/cleanup.log; fi
  done
}
trap cleanup EXIT; trap 'exit 130' INT; trap 'exit 143' TERM

rc=0
timeout -k 10 1080 docker build --progress=plain -t "$TAG" -f "$KIT/image/Dockerfile.$D" "$KIT/image" >out/build.log 2>&1 || rc=$?
echo "build_exit=$rc" | tee out/status.txt
[ "$rc" -eq 0 ] || { tail -n 40 out/build.log; exit 1; }
docker image inspect "$TAG" >out/image.json

# box NAME SECONDS SECCOMP ARGS...: one container, its receipts in out/NAME.*
box() {
  local name=$1 secs=$2 sec=$3 c pid rc=0 bytes cid f; shift 3
  c="sugar39-$D-$name-$RUNID"; OWN+=("$c")
  local opt=(); [ "$sec" = default ] || opt=(--security-opt "seccomp=$sec")
  (ulimit -f 16384; exec timeout -k 10 "$secs" docker run --name "$c" --network=none --user 1000:1000 \
    --cpus=2 --memory=3g --memory-swap=3g --pids-limit=512 --cap-drop=ALL --security-opt=no-new-privileges "${opt[@]}" \
    --read-only --log-driver=none --tmpfs /tmp:rw,exec,nosuid,nodev,size=768m,mode=1777 \
    --mount "type=bind,src=$KIT,dst=/kit,readonly" --mount "type=bind,src=$OUT/box,dst=/out" \
    "$TAG" env -i PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin sh /kit/entry.sh "$@") >"out/$name.stdout" 2>"out/$name.stderr" &
  pid=$!
  while kill -0 "$pid" 2>/dev/null; do
    cid="$(docker inspect --format '{{if .State.Running}}{{.Id}}{{end}}' "$c" 2>/dev/null || true)"
    if [ -n "$cid" ]; then
      [ -s "out/$name.inspect-running.json" ] || docker inspect "$c" >"out/$name.inspect-running.json" 2>/dev/null || true
      for f in memory.max memory.peak memory.events pids.peak; do
        if [ -r "/sys/fs/cgroup/system.slice/docker-$cid.scope/$f" ]; then printf '%s=%s\n' "$f" "$(tr '\n' ' ' <"/sys/fs/cgroup/system.slice/docker-$cid.scope/$f" 2>/dev/null || true)"; fi
      done >"out/$name.cgroup.tmp"
      if [ -s "out/$name.cgroup.tmp" ]; then mv "out/$name.cgroup.tmp" "out/$name.cgroup.txt"; fi
    fi
    bytes="$(du -sb out 2>/dev/null | awk '{print $1}')"
    if [ "${bytes:-0}" -gt "$CAP" ]; then echo "$name output_cap_reached=$bytes" >>out/status.txt; docker kill "$c" >/dev/null 2>&1 || true; break; fi
    sleep 1
  done
  wait "$pid" || rc=$?
  rm -f "out/$name.cgroup.tmp"
  if [ "$(docker inspect --format '{{.State.Running}}' "$c" 2>/dev/null || true)" = "true" ]; then
    echo "$name still_running=1" >>out/status.txt; docker kill "$c" >/dev/null 2>&1 || true
    [ "$rc" -ne 0 ] || rc=125
  fi
  docker inspect "$c" >"out/$name.inspect-exited.json" 2>/dev/null || true
  docker rm -f "$c" >/dev/null 2>&1 || echo "$name rm_failed=1" >>out/status.txt
  echo "${name}_exit=$rc" | tee -a out/status.txt
  return "$rc"
}

# Profile A is the default syscall filter. Profile B differs only in that filter and is used once, only if the preflight fails under A.
PROFILE=default
if ! box preflightA 60 default preflight; then
  mv out/box/preflight.json out/box/preflightA.json 2>/dev/null || true
  PROFILE=unconfined
  box preflightB 60 unconfined preflight || { echo "stop=preflight" >>out/status.txt; cat out/preflight*.std*; exit 1; }
fi
echo "seccomp_profile=$PROFILE" | tee -a out/status.txt
rc=0; box sessions 1500 "$PROFILE" sessions "$D" || rc=$?
cat out/sessions.stdout
python3 -I - <<'P' || true
import json
print(json.dumps(json.load(open("out/box/sessions/summary.json"))["controls"]))
P
exit "$rc"
