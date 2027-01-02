#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Drive the Finance Sugar activity via AT-SPI, xdotool, and D-Bus."""

import argparse, json, os, shutil, subprocess, sys, time
from pathlib import Path
import dbus
import gi

gi.require_version("Atspi", "2.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Atspi, Gdk, GLib


def _safe(fn, default=None):
    try: return fn()
    except (GLib.Error, AttributeError): return default

def _children(acc):
    n = _safe(acc.get_child_count, 0) or 0
    return [c for i in range(n) if (c := _safe(lambda i=i: acc.get_child_at_index(i))) is not None]

def _walk(acc):
    yield acc
    for ch in _children(acc): yield from _walk(ch)

def _showing(acc):
    st = _safe(acc.get_state_set)
    return bool(st and _safe(lambda: st.contains(Atspi.StateType.SHOWING), False))

def _poll(fn, timeout, step=0.15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if (val := fn()): return val
        time.sleep(step)
    return fn()

def _stop_proc(proc):
    if proc is None or proc.poll() is not None: return
    try: proc.terminate(); proc.wait(timeout=5)
    except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=5)
    except OSError: pass


class Driver:
    """Single-session Finance UI driver."""

    def __init__(self, args):
        self.activity_dir, self.out_dir = Path(args.activity).resolve(), Path(args.out).resolve()
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.cases, self.seed, self.launcher = json.loads(args.cases), str(args.seed), args.launcher
        self.home, self.errors, self.log_offsets = Path(os.environ.get("HOME", "")), [], {}
        self.act_log = self.act_proc = self.metacity_proc = None
        self.last_click = 0.0

    def sh(self, *argv):
        """Run xdotool with a 15 s timeout."""
        subprocess.run(["xdotool", *argv], check=True, timeout=15, capture_output=True)

    def pointer(self):
        """Return the pointer position as (x, y)."""
        out = subprocess.run(["xdotool", "getmouselocation", "--shell"], check=True, timeout=15, capture_output=True, text=True).stdout
        pos = dict(ln.split("=", 1) for ln in out.splitlines() if "=" in ln)
        return int(pos["X"]), int(pos["Y"])

    def key(self, *keys):
        """Send key events via xdotool."""
        self.sh("key", "--delay", "40", *keys)

    def typ(self, text):
        """Type literal text via xdotool."""
        if text != "":
            self.sh("type", "--delay", "40", "--", text)

    def shot(self, name):
        """Capture root window PNG screenshot without raising."""
        try:
            if (root := Gdk.get_default_root_window()) is None: raise RuntimeError("no root window")
            if (pb := Gdk.pixbuf_get_from_window(root, 0, 0, root.get_width(), root.get_height())) is None:
                raise RuntimeError("pixbuf_get_from_window returned None")
            pb.savev(str(self.out_dir / name), "png", [], [])
        except Exception as exc:
            self.errors.append(f"shot {name}: {type(exc).__name__}: {exc}")

    def new_log(self):
        """Return tail 1500 chars of new log text if it contains Traceback."""
        files = [self.act_log] if self.act_log and self.act_log.is_file() else []
        if (sugar_dir := self.home / ".sugar").is_dir(): files.extend(sorted(sugar_dir.rglob("*.log")))
        chunks = []
        for path in files:
            try:
                off = 0 if path.stat().st_size < self.log_offsets.get(path, 0) else self.log_offsets.get(path, 0)
                with path.open("rb") as fh:
                    fh.seek(off); data = fh.read(); self.log_offsets[path] = fh.tell()
                if data: chunks.append(data.decode("utf-8", errors="replace"))
            except OSError: continue
        text = "\n".join(chunks)
        return text[-1500:] if "Traceback" in text else None

    def find_app(self):
        """Find the Sugar activity application in the AT-SPI desktop."""
        if (desk := Atspi.get_desktop(0)) is None:
            return None
        _safe(desk.clear_cache)
        lname = Path(self.launcher).name
        for app in _children(desk):
            name = _safe(app.get_name) or ""
            if "sugar-activity3" in name or (lname and lname in name):
                _safe(app.clear_cache); return app
        return None

    def click(self, acc):
        """Move pointer to centre of screen extents and click button 1."""
        comp = acc.get_component_iface() if hasattr(acc, "get_component_iface") else acc
        if comp is None: raise RuntimeError("accessible has no component interface")
        rect = comp.get_extents(Atspi.CoordType.SCREEN)
        if rect.width <= 0 or rect.height <= 0: raise RuntimeError(f"empty extents {rect.width}x{rect.height}")
        if (gap := 0.7 - (time.monotonic() - self.last_click)) > 0: time.sleep(gap)
        want = (int(rect.x + rect.width // 2), int(rect.y + rect.height // 2))
        self.sh("mousemove", str(want[0]), str(want[1]))
        if not _poll(lambda: self.pointer() == want, 3.0, 0.05):
            raise RuntimeError(f"pointer at {self.pointer()}, wanted {want}")
        self.sh("click", "1"); self.last_click = time.monotonic()

    def _showing_nodes(self, app, roles):
        return [a for a in _walk(app) if _safe(a.get_role_name) in roles and _showing(a)]

    def toplevels(self):
        """Count showing top-level windows; the table's search box would be a second one."""
        if (app := self.find_app()) is None:
            return 0
        return sum(1 for a in _children(app) if _showing(a))

    def table_cells(self):
        """Return (rows, cell_accs) for the showing register table."""
        if (app := self.find_app()) is None:
            return [], []
        for tbl in self._showing_nodes(app, ("table",)):
            cells = [c for c in _walk(tbl) if _safe(c.get_role_name) == "table cell"]
            groups = [cells[k : k + 4] for k in range(0, len(cells) - (len(cells) % 4), 4)]
            return [[_safe(c.get_name) or "" for c in g] for g in groups], groups
        return [], []

    def table(self):
        """Return rows of the showing register table."""
        return self.table_cells()[0]

    def balance(self):
        """Return the showing Balance label text or None."""
        if (app := self.find_app()) is None:
            return None
        for acc in self._showing_nodes(app, ("label",)):
            if (name := _safe(acc.get_name) or "").startswith("Balance:"):
                return name
        return None

    def _alert_parts(self):
        if (app := self.find_app()) is None:
            return None, None, ""
        inv = ok_btn = None
        for acc in self._showing_nodes(app, ("label", "push button", "button")):
            role, name = _safe(acc.get_role_name), _safe(acc.get_name) or ""
            if role == "label" and name == "Invalid Value":
                inv = acc
            elif role in ("push button", "button") and name == "Ok":
                ok_btn = acc
        parts = []
        if inv is not None and (parent := _safe(inv.get_parent)) is not None:
            parts = [nm for ch in _children(parent) if _safe(ch.get_role_name) == "label" and _showing(ch) and (nm := _safe(ch.get_name) or "") and nm != "Invalid Value"]
        return inv, ok_btn, " ".join(parts)

    def alert(self):
        """Return True if the showing Invalid Value label is present."""
        return self._alert_parts()[0] is not None

    def dismiss_alert(self):
        """Click the showing Ok button and wait until the alert disappears."""
        if (ok_btn := self._alert_parts()[1]) is None:
            return False
        self.click(ok_btn)
        return bool(_poll(lambda: not self.alert(), 5.0, 0.1))

    def rebuild(self, expected_rows):
        """Rebuild register table via ctrl+2 then ctrl+1 and poll up to 5 s."""
        self.key("ctrl+2"); time.sleep(0.3); self.key("ctrl+1"); time.sleep(0.3)
        last_rows = []
        def check():
            nonlocal last_rows
            if (app := self.find_app()) is not None and self._showing_nodes(app, ("table",)):
                last_rows = self.table()
                return len(last_rows) == expected_rows
            return False
        _poll(check, 5.0, 0.15)
        return last_rows

    def _start_act(self, argv, log_name):
        self.act_log = self.out_dir / log_name
        fh = self.act_log.open("wb")
        return subprocess.Popen(argv, cwd=str(self.activity_dir), stdout=fh, stderr=subprocess.STDOUT), fh

    def _wait_ready(self, timeout=40.0):
        return bool(_poll(lambda: (app := self.find_app()) is not None and bool(self._showing_nodes(app, ("frame",))) and self.balance() is not None, timeout, 0.25))

    def _find_row(self, cat):
        rows, accs = self.table_cells()
        for idx, row in enumerate(rows):
            if row[0] == cat:
                return idx, row, accs[idx]
        return None, None, None

    def _enter_amount(self, cat, value, wait_ret, shot_prefix=None):
        _, _, cells = self._find_row(cat)
        if cells is None:
            raise RuntimeError(f"row {cat} not found for amount edit")
        self.click(cells[3])  # selects the row
        self.click(cells[3])  # opens the editor, or only places its cursor if it is open already
        time.sleep(0.7); self.key("Home"); self.key("shift+End"); self.typ(value)
        if shot_prefix:
            time.sleep(0.3); self.shot(f"{shot_prefix}-typed.png")
        if (tops := self.toplevels()) != 1:
            raise RuntimeError(f"typed text may be outside the amount field: {tops} windows showing")
        self.key("Return"); time.sleep(wait_ret)
        if shot_prefix:
            self.shot(f"{shot_prefix}-after.png")
        _, _, msg = self._alert_parts()
        al = self.alert()
        return al, msg, self.balance(), self.new_log(), (self.dismiss_alert() if al else None)

    def run_case(self, i, text):
        """Execute steps 2a-2d for one test case."""
        cat, rec = f"case{i}", {"index": i, "category": f"case{i}", "text": text}
        try:
            self.key("ctrl+a"); time.sleep(0.6); self.typ(cat); self.key("Return"); time.sleep(0.4)
            rows = self.rebuild(i)
            idx, _, _ = self._find_row(cat)
            rec["row_created"] = idx is not None
            if idx is None:
                raise RuntimeError(f"row {cat} missing (rows={len(rows)})")
            self.new_log()
            sal, _, sbal, slog, _ = self._enter_amount(cat, self.seed, 0.5)
            rec.update({"seed_alert": sal, "seed_balance": sbal, "seed_log": slog})
            self.rebuild(i)
            rec["seed_shown"] = r[3] if (r := self._find_row(cat)[1]) else None
            al, msg, bal, log, gone = self._enter_amount(cat, text, 0.6, f"{i:02d}")
            rec.update({"alert": al, "alert_message": msg if al else "", "balance_after": bal, "log": log})
            if al:
                rec["alert_gone"] = gone
            self.rebuild(i)
            rec["shown"], rec["date"] = (r[3], r[2]) if (r := self._find_row(cat)[1]) else (None, None)
        except Exception as exc:
            rec["error"] = f"{type(exc).__name__}: {exc}"[:300]
            self.shot(f"{i:02d}-error.png")
            for fn in (lambda: self.key("Escape"), lambda: self.dismiss_alert() if self.alert() else None):
                try: fn()
                except Exception: pass
        return rec

    def _ds(self):
        return dbus.Interface(dbus.SessionBus().get_object("org.laptop.sugar.DataStore", "/org/laptop/sugar/DataStore"), "org.laptop.sugar.DataStore")

    def _ds_read(self, uid, fname):
        dest = self.out_dir / fname
        try:
            shutil.copy2(str(self._ds().get_filename(uid)), dest)
            return json.loads(dest.read_text(encoding="utf-8"))
        except Exception as exc:
            return f"{type(exc).__name__}: {exc}"

    def _close(self):
        self.key("ctrl+q")
        try:
            self.act_proc.wait(timeout=30); return self.act_proc.returncode
        except subprocess.TimeoutExpired:
            _stop_proc(self.act_proc); return None

    def run(self):
        """Run full driver session and write result.json atomically."""
        t0 = time.monotonic()
        res = {"argv": sys.argv, "cases": self.cases, "seed": self.seed, "python": sys.version, "lang": os.environ.get("LANG", ""), "results": [], "errors": self.errors}
        mfh = afh1 = afh2 = None
        try:
            mfh = (self.out_dir / "metacity.log").open("wb")
            self.metacity_proc = subprocess.Popen(["metacity", "--sm-disable", "--no-composite"], stdout=mfh, stderr=subprocess.STDOUT)
            time.sleep(0.5)
            self.act_proc, afh1 = self._start_act([self.launcher, str(self.activity_dir)], "activity-1.log")
            start_ok = self._wait_ready(40.0); time.sleep(1.0)
            res["start_ok"] = start_ok; self.shot("00-start.png"); self.new_log()
            if start_ok:
                res["results"] = [self.run_case(i, text) for i, text in enumerate(self.cases, 1)]
                res["table_before_close"], res["balance_before_close"] = self.rebuild(len(self.cases)), self.balance()
                self.shot("90-before-close.png"); res["close_rc"] = self._close()
            else:
                self.errors.append("activity did not become ready within 40 s")
            uid = None
            try:
                raw, _ = self._ds().find(dbus.Dictionary({}, signature="sv"), dbus.Array(["uid", "title", "activity", "mime_type"], signature="s"))
                res["entries"] = [{str(k): str(v) for k, v in e.items()} for e in raw]
                uid = res["entries"][0]["uid"] if len(res["entries"]) == 1 and "uid" in res["entries"][0] else None
                res["uid"] = uid
                if uid:
                    res["saved_1"] = self._ds_read(uid, "saved-1.json")
            except Exception as exc:
                self.errors.append(f"datastore: {type(exc).__name__}: {exc}")
            if uid:
                self.act_proc, afh2 = self._start_act([self.launcher, "-o", uid, str(self.activity_dir)], "activity-2.log")
                reopen_ok = self._wait_ready(40.0)
                if reopen_ok:
                    _poll(lambda: len(self.table()) >= len(self.cases), 10.0, 0.25)
                res.update({"reopen_ok": reopen_ok, "table_after_reopen": self.table(), "balance_after_reopen": self.balance()})
                self.shot("91-reopened.png"); res["reopen_close_rc"] = self._close()
                res["saved_2"] = self._ds_read(uid, "saved-2.json")
        except Exception as exc:
            self.errors.append(f"driver: {type(exc).__name__}: {exc}")
        finally:
            _stop_proc(self.act_proc); _stop_proc(self.metacity_proc)
            for fh in (afh1, afh2, mfh):
                if fh is not None: fh.close()
            res["duration_s"] = round(time.monotonic() - t0, 3)
            tmp = self.out_dir / ".result.json.tmp"
            tmp.write_text(json.dumps(res, indent=2, default=str), encoding="utf-8", newline="\n")
            os.replace(tmp, self.out_dir / "result.json")
        ok = bool(res.get("start_ok") and res.get("uid") and res.get("reopen_ok")) and len(res["results"]) == len(self.cases) and all("error" not in r for r in res["results"])
        return 0 if ok else 3


def main():
    p = argparse.ArgumentParser(description="Drive Finance activity in one X session.")
    p.add_argument("--activity", required=True); p.add_argument("--out", required=True)
    p.add_argument("--cases", required=True); p.add_argument("--seed", default="7")
    p.add_argument("--launcher", default="sugar-activity3")
    return Driver(p.parse_args()).run()


if __name__ == "__main__":
    sys.exit(main())
