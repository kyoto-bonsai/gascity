#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Evaluate parse.py across trees in isolated subprocesses without GTK or Sugar."""

import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import platform
import runpy
import subprocess
import sys
import types
from pathlib import Path

TREES = ("base", "oldhead", "head")
CASES = ["20+5", "True", "True+2", "False", "12.50", "abc", "0", "2+2"]
STAND_INS = [
    "gi",
    "gi.repository",
    "sugar3",
    "sugar3.graphics",
    "sugar3.graphics.alert",
    "sugar3.graphics.icon",
]


def _sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def install_stand_ins():
    """Populate sys.modules with stand-in GTK and Sugar modules."""
    gi_mod = types.ModuleType("gi")
    gi_mod.require_version = lambda *a, **kw: None
    gi_repo = types.ModuleType("gi.repository")
    gi_repo.Gtk = type("Gtk", (), {})
    gi_mod.repository = gi_repo

    s3 = types.ModuleType("sugar3")
    s3_gfx = types.ModuleType("sugar3.graphics")
    s3_alert = types.ModuleType("sugar3.graphics.alert")
    s3_alert.Alert = type("Alert", (), {})
    s3_icon = types.ModuleType("sugar3.graphics.icon")
    s3_icon.Icon = type("Icon", (), {})
    s3.graphics = s3_gfx
    s3_gfx.alert = s3_alert
    s3_gfx.icon = s3_icon

    sys.modules["gi"] = gi_mod
    sys.modules["gi.repository"] = gi_repo
    sys.modules["sugar3"] = s3
    sys.modules["sugar3.graphics"] = s3_gfx
    sys.modules["sugar3.graphics.alert"] = s3_alert
    sys.modules["sugar3.graphics.icon"] = s3_icon


def run_one(tree_file):
    """Evaluate parse.evaluate and __main__ self-check for one parse.py file."""
    install_stand_ins()
    path = Path(tree_file).resolve()
    spec = importlib.util.spec_from_file_location("parse", str(path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load spec for {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["parse"] = mod
    spec.loader.exec_module(mod)

    rows = []
    for text in CASES:
        try:
            val = mod.evaluate(text)
            rows.append({
                "input": text,
                "repr": repr(val),
                "type": type(val).__name__,
                "exc_type": None,
                "exc_msg": None,
            })
        except Exception as exc:
            rows.append({
                "input": text,
                "repr": None,
                "type": None,
                "exc_type": type(exc).__name__,
                "exc_msg": str(exc),
            })

    buf = io.StringIO()
    sc_exc = None
    try:
        with contextlib.redirect_stdout(buf):
            runpy.run_path(str(path), run_name="__main__")
    except BaseException as exc:
        sc_exc = f"{type(exc).__name__}: {exc}"

    lines = buf.getvalue().splitlines()
    selfcheck = {
        "pass": sum(1 for ln in lines if ln.startswith("pass;")),
        "fail": sum(1 for ln in lines if ln.startswith("fail;")),
        "exception": sc_exc,
    }
    sys.stdout.write(json.dumps({"rows": rows, "selfcheck": selfcheck}, ensure_ascii=True) + "\n")
    return 0


def _ascii(text):
    return text.encode("ascii", "replace").decode("ascii")


def run_parent(sources, out_file):
    """Run isolated child checks for base, oldhead, and head and write JSON."""
    src_dir = Path(sources).resolve()
    self_path = Path(__file__).resolve()
    trees = {}
    had_error = False

    for tree in TREES:
        tf = src_dir / tree / "parse.py"
        if not tf.is_file():
            had_error = True
            trees[tree] = {"sha256": None, "error": f"missing {tf}"}
            continue
        sha = _sha256(tf)
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-B", str(self_path), "--one", str(tf)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
            child = json.loads(proc.stdout)
            trees[tree] = {
                "sha256": sha,
                "rows": child["rows"],
                "selfcheck": child["selfcheck"],
            }
            if proc.returncode != 0:
                had_error = True
                trees[tree]["returncode"] = proc.returncode
        except Exception as exc:
            had_error = True
            trees[tree] = {"sha256": sha, "error": f"{type(exc).__name__}: {exc}"}

    out_path = Path(out_file).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "system": platform.system(),
        "python": platform.python_version(),
        "locale": "C default",
        "stand_ins": list(STAND_INS),
        "trees": trees,
    }
    tmp = out_path.with_name(f".{out_path.name}.tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8", newline="\n")
    os.replace(tmp, out_path)

    sys.stdout.write(_ascii(f"{'tree':<8} {'input':<8} {'result / exception':<30} {'type'}\n"))
    for tree in TREES:
        info = trees[tree]
        if "rows" not in info:
            sys.stdout.write(_ascii(f"{tree:<8} {'-':<8} {info.get('error', 'error'):<30} -\n"))
            continue
        for r in info["rows"]:
            if r["exc_type"]:
                res_s = f"{r['exc_type']}: {r['exc_msg']}"
                typ_s = "-"
            else:
                res_s = r["repr"]
                typ_s = r["type"]
            sys.stdout.write(_ascii(f"{tree:<8} {r['input']:<8} {res_s:<30} {typ_s}\n"))
        sc = info["selfcheck"]
        sys.stdout.write(
            _ascii(f"{tree:<8} selfcheck pass={sc['pass']} fail={sc['fail']} exc={sc['exception']}\n")
        )
    return 1 if had_error else 0


def main():
    p = argparse.ArgumentParser(description="Evaluate parse.py across trees.")
    p.add_argument("--sources")
    p.add_argument("--out")
    p.add_argument("--one", help=argparse.SUPPRESS)
    args = p.parse_args()
    if args.one:
        return run_one(args.one)
    if not args.sources or not args.out:
        p.error("--sources and --out are required")
    return run_parent(args.sources, args.out)


if __name__ == "__main__":
    sys.exit(main())
