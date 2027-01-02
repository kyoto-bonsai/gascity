#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# wrap.sh COMMAND...: starts a private accessibility bus for this session, then runs COMMAND on it
set -u
a=$XDG_RUNTIME_DIR/a11y; mkdir -p "$a/services" || exit 90
printf '[D-BUS Service]\nName=org.a11y.atspi.Registry\nExec=%s\n' "${REGISTRYD:-/usr/libexec/at-spi2-registryd}" >"$a/services/registry.service"
cat >"$a/bus.conf" <<X
<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>accessibility</type><servicedir>$a/services</servicedir><auth>EXTERNAL</auth>
<listen>unix:path=$a/bus.sock</listen>
<policy context="default"><allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy></busconfig>
X
# exported first: the registry is started by this bus and inherits its environment
export AT_SPI_BUS_ADDRESS="unix:path=$a/bus.sock"
dbus-daemon --config-file="$a/bus.conf" --nofork --nopidfile & bus=$!
n=0; until [ -S "$a/bus.sock" ]; do n=$((n+1)); [ $n -le 100 ] || { echo "accessibility bus did not start" >&2; exit 91; }; sleep 0.1; done
"$@"; rc=$?
kill "$bus" 2>/dev/null
exit $rc
