#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""preflight.py OUT.json: can this container load images and both locales? Nothing of the project is used."""
import json
import locale
import os
import sys

import cairo
import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf  # noqa: E402

SVG = ('<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" width="55" height="55">'
       '<rect x="5" y="5" width="45" height="45" fill="#ff0000"/></svg>')
res = {"python": sys.version, "uid": os.getuid(), "checks": {}, "ok": False}


def check(name, fn):
    try:
        res["checks"][name] = {"ok": True, "value": fn()}
    except Exception as exc:
        res["checks"][name] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def load(path):
    p = GdkPixbuf.Pixbuf.new_from_file_at_size(path, 40, 40)
    return [p.get_width(), p.get_height()]


def point(name):
    locale.setlocale(locale.LC_ALL, name)
    return locale.localeconv()["decimal_point"]


with open("/tmp/preflight.svg", "w", encoding="utf-8") as fh:
    fh.write(SVG)
cairo.ImageSurface(cairo.FORMAT_ARGB32, 50, 50).write_to_png("/tmp/preflight.png")
check("svg", lambda: load("/tmp/preflight.svg"))
check("png", lambda: load("/tmp/preflight.png"))
check("en_US.UTF-8", lambda: point("en_US.UTF-8"))
check("de_DE.UTF-8", lambda: point("de_DE.UTF-8"))
check("interfaces", lambda: sorted(os.listdir("/sys/class/net")))
res["ok"] = (all(c["ok"] for c in res["checks"].values())
             and res["checks"]["en_US.UTF-8"]["value"] == "." and res["checks"]["de_DE.UTF-8"]["value"] == ",")
with open(sys.argv[1], "w", encoding="utf-8") as fh:
    json.dump(res, fh, indent=2)
print(json.dumps(res))
sys.exit(0 if res["ok"] else 1)
