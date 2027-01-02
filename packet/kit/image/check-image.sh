#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# check-image.sh MINOR: runs while the image is built; stops the build when something the sessions need is missing
set -eu
for c in sugar-activity3 Xvfb xkbcomp metacity xdotool dbus-run-session dbus-daemon dbus-uuidgen locale; do
  command -v "$c" >/dev/null || { echo "missing command: $c" >&2; exit 1; }
done
[ -x /usr/libexec/at-spi2-registryd ] || { echo "missing /usr/libexec/at-spi2-registryd" >&2; exit 1; }
for s in org.laptop.sugar.DataStore org.freedesktop.Telepathy.AccountManager; do
  f=/usr/share/dbus-1/services/$s.service
  x=$(sed -n 's/^Exec *= *\([^ ]*\).*/\1/p' "$f")
  [ -x "$x" ] || { echo "no program behind $f: $x" >&2; exit 1; }
done
for l in en_US de_DE; do
  locale -a | grep -qiE "^$l\.utf-?8\$" || { echo "missing locale $l" >&2; exit 1; }
done
python3 -I - "$1" <<'P'
import sys
assert "%d.%d" % sys.version_info[:2] == sys.argv[1], sys.version
import gi
for n, v in (("Gtk", "3.0"), ("Gdk", "3.0"), ("PangoCairo", "1.0"), ("GdkPixbuf", "2.0"), ("Rsvg", "2.0"),
             ("Atspi", "2.0"), ("SugarExt", "1.0"), ("TelepathyGLib", "0.12")):
    gi.require_version(n, v)
import cairo, dateutil, dbus, decorator, xapian  # noqa: E401,F401
print("image check ok, python", sys.version.split()[0])
P
