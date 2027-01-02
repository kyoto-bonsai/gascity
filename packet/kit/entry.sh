#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# entry.sh preflight|sessions LABEL: the only command that runs inside the container
set -u
mkdir -p /tmp/home /tmp/.X11-unix && chmod 0700 /tmp/home && chmod 1777 /tmp/.X11-unix || exit 92
export HOME=/tmp/home GSETTINGS_BACKEND=memory PYTHONDONTWRITEBYTECODE=1
case "$1" in
  preflight) exec python3 -I -B /kit/preflight.py /out/preflight.json ;;
  sessions) export DRIVER_WRAP="sh /kit/wrap.sh"
    exec python3 -B /kit/run_sessions.py --sources /kit/sources --kit /kit --out /out/sessions --scratch /tmp/s --label "$2" ;;
  *) echo "usage: entry.sh preflight|sessions LABEL" >&2; exit 64 ;;
esac
