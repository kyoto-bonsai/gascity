#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run all Finance UI sessions sequentially in isolated Xvfb instances."""

import argparse
import hashlib
import json
import os
import platform
import shlex
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

PKG_KEYS = (
    "sugar", "carquinyol", "mission-control", "gtk3", "libgtk-3",
    "python3-gobject", "python3-gi", "metacity", "xorg-x11-server-xvfb", "xvfb", "xdotool",
)


def default_sessions(kit):
    """Return the default list of test sessions."""
    en = ["20+5", "True", "True+2", "False", "12.50", "abc"]
    de = ["20+5", "12.50", "12,50", "True"]
    out = [{
        "tree": "standin", "lang": "en_US.UTF-8", "rep": 1, "cases": ["12.50", "abc", "True+2"],
        "activity": str(Path(kit).resolve() / "standin" / "Standin.activity"),
    }]
    out.extend({"tree": t, "lang": "en_US.UTF-8", "rep": r, "cases": en} for r in (1, 2) for t in ("base", "oldhead", "head"))
    out.extend({"tree": "head", "lang": "de_DE.UTF-8", "rep": r, "cases": de} for r in (1, 2))
    return out


def _sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _atomic_write(path, text):
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def _run_lines(cmd, timeout=15):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return [ln for ln in p.stdout.splitlines() if ln.strip()] if p.returncode == 0 else []
    except (OSError, subprocess.SubprocessError):
        return []


def collect_versions(out_dir, label):
    """Collect python, OS, locale, and package versions into versions.json."""
    pretty = ""
    if (os_rel := Path("/etc/os-release")).is_file():
        for ln in os_rel.read_text(encoding="utf-8", errors="replace").splitlines():
            if ln.startswith("PRETTY_NAME="):
                pretty = ln.split("=", 1)[1].strip().strip('"')
                break
    locales = _run_lines(["locale", "-a"])
    cmd = (
        ["rpm", "-qa", "--qf", "%{NAME} %{EVR}\n"] if shutil.which("rpm")
        else ["dpkg-query", "-W", "-f", "${Package} ${Version}\n"] if shutil.which("dpkg-query")
        else None
    )
    listed = Path("/opt/packages.txt")  # written when the image was built
    if listed.is_file():
        pkgs = sorted(ln for ln in listed.read_text(encoding="utf-8").splitlines() if ln.strip())
    else:
        pkgs = sorted(_run_lines(cmd, timeout=30)) if cmd else []
    _atomic_write(out_dir / "packages.txt", "\n".join(pkgs) + ("\n" if pkgs else ""))
    matched = [ln for ln in pkgs if any(k in ln.split(" ", 1)[0].lower() for k in PKG_KEYS)]
    data = {
        "label": label, "python": platform.python_version(), "platform": platform.platform(),
        "os_pretty_name": pretty, "locales": locales, "packages": matched,
    }
    _atomic_write(out_dir / "versions.json", json.dumps(data, indent=2))


def _extract_amount(saved, cat):
    txs = saved.get("transactions", []) if isinstance(saved, dict) else saved if isinstance(saved, list) else []
    if not isinstance(txs, list):
        txs = []
    for tx in txs:
        if isinstance(tx, dict) and tx.get("category") == cat:
            if "amount" not in tx:
                return "", "missing", None
            val = tx["amount"]
            jtype = (
                "boolean" if isinstance(val, bool) else "integer" if isinstance(val, int)
                else "number" if isinstance(val, float) else "null" if val is None
                else "string" if isinstance(val, str) else type(val).__name__
            )
            return json.dumps(val), jtype, val
    return "", "missing", None


def _reopen_shown(table, cat):
    if isinstance(table, list):
        for row in table:
            if isinstance(row, list) and len(row) >= 4 and row[0] == cat:
                return row[3]
    return None


def summarize_session(sess, s_out, rc, timeout, parse_sha, err):
    """Build summary dict for a single session from its result.json."""
    name = f"{sess['tree']}-{sess['lang'][:5]}-r{sess['rep']}"
    res_path = s_out / "result.json"
    has_result, res = res_path.is_file(), {}
    if has_result:
        try:
            res = json.loads(res_path.read_text(encoding="utf-8"))
        except Exception as exc:
            err, has_result = err or f"bad result.json: {exc}", False

    by_idx = {r.get("index"): r for r in res.get("results", []) if isinstance(r, dict)}
    rows = []
    for i, ctext in enumerate(sess["cases"], 1):
        cat, r = f"case{i}", by_idx.get(i, {})
        log_txt = r.get("log") or ""
        last_line = log_txt.rstrip("\r\n").splitlines()[-1] if log_txt.strip() else ""
        s1_txt, s1_type, s1_val = _extract_amount(res.get("saved_1"), cat)
        s2_txt, s2_type, s2_val = _extract_amount(res.get("saved_2"), cat)
        rows.append({
            "case": cat, "text": r.get("text", ctext),
            "seed_shown": r.get("seed_shown"), "shown": r.get("shown"), "alert": r.get("alert"),
            "log_last_line": last_line, "saved_1_text": s1_txt, "saved_1_type": s1_type,
            "_saved_1_val": s1_val, "shown_after_reopen": _reopen_shown(res.get("table_after_reopen"), cat),
            "saved_2_text": s2_txt, "saved_2_type": s2_type, "_saved_2_val": s2_val,
            "error": r.get("error") or err,
        })
    return {
        "name": name, "tree": sess["tree"], "lang": sess["lang"], "rep": sess["rep"],
        "parse_sha256": parse_sha, "driver_rc": rc, "timeout": timeout,
        "has_result": has_result, "error": err, "rows": rows,
    }


def compute_controls(summaries):
    """Compute neutral factual control indicators across completed sessions."""
    if not summaries:
        return {"standin_channels_work": None, "oldhead_true_becomes_1": None, "head_plain_number_saved": None, "repeats_equal": None, "sessions_complete": None}
    oh = [r for s in summaries if s["tree"] == "oldhead" for r in s["rows"] if r["text"] == "True"]
    oh_ctrl = None if not oh else all(r["_saved_1_val"] is not None and not isinstance(r["_saved_1_val"], bool) and r["_saved_1_val"] == 1 for r in oh)
    hd = [r for s in summaries if s["tree"] == "head" and s["lang"].startswith("en_US") for r in s["rows"] if r["text"] == "12.50"]
    hd_ctrl = None if not hd else all(r["_saved_1_val"] is not None and not isinstance(r["_saved_1_val"], bool) and r["_saved_1_val"] == 12.5 for r in hd)
    st = {r["text"]: r for s in summaries if s["tree"] == "standin" and s["lang"].startswith("en_US") for r in s["rows"]}
    st_ctrl = None
    if st:
        num, bad, exc = (st.get(k, {}) for k in ("12.50", "abc", "True+2"))
        st_ctrl = bool(
            num.get("_saved_1_val") == 12.5 and num.get("_saved_2_val") == 12.5 and num.get("alert") is False
            and num.get("shown") == num.get("shown_after_reopen") == "12.50"
            and bad.get("alert") is True and bad.get("_saved_1_val") == 7
            and exc.get("alert") is False and exc.get("_saved_1_val") == 7
            and "stand-in exception" in (exc.get("log_last_line") or "")
        )
    groups = {}
    for s in summaries:
        norm = [{k: v for k, v in r.items() if k not in ("log_last_line", "_saved_1_val", "_saved_2_val")} for r in s["rows"]]
        groups.setdefault((s["tree"], s["lang"]), []).append(norm)
    return {
        "standin_channels_work": st_ctrl, "oldhead_true_becomes_1": oh_ctrl,
        "head_plain_number_saved": hd_ctrl,
        "repeats_equal": all(all(g == grp[0] for g in grp[1:]) for grp in groups.values()),
        "sessions_complete": all(s["driver_rc"] == 0 and not s["timeout"] for s in summaries),
    }


def _esc(val):
    s = "" if val is None else str(val)
    return s.replace("|", "\\|").replace("`", "\\`").replace("\n", " ").replace("\r", "")


def write_summaries(out_dir, label, summaries):
    """Write summary.json and summary.md atomically and return summary.md text."""
    controls = compute_controls(summaries)
    clean_sessions, md_parts = [], [f"# Summary ({_esc(label)})\n"]
    cols = ["case", "text", "seed_shown", "shown", "alert", "log_last_line", "saved_1", "shown_after_reopen", "saved_2", "error"]
    for s in summaries:
        clean_rows = [{k: v for k, v in r.items() if not k.startswith("_")} for r in s["rows"]]
        clean_sessions.append({**{k: v for k, v in s.items() if k != "rows"}, "rows": clean_rows})
        md_parts.extend([
            f"\n## {_esc(s['name'])} (rc={s['driver_rc']}, timeout={s['timeout']})\n",
            "| " + " | ".join(cols) + " |\n",
            "| " + " | ".join("---" for _ in cols) + " |\n",
        ])
        for r in clean_rows:
            s1 = f"{r['saved_1_text']} ({r['saved_1_type']})" if r["saved_1_text"] else r["saved_1_type"]
            s2 = f"{r['saved_2_text']} ({r['saved_2_type']})" if r["saved_2_text"] else r["saved_2_type"]
            vals = [r["case"], r["text"], r["seed_shown"], r["shown"], r["alert"], r["log_last_line"], s1, r["shown_after_reopen"], s2, r["error"]]
            md_parts.append("| " + " | ".join(_esc(v) for v in vals) + " |\n")

    _atomic_write(out_dir / "summary.json", json.dumps({"label": label, "controls": controls, "sessions": clean_sessions}, indent=2))
    md_text = "".join(md_parts)
    _atomic_write(out_dir / "summary.md", md_text)
    return md_text


def _copy_sugar_logs(home_dir, s_out):
    if not (sugar_dir := home_dir / ".sugar").is_dir():
        return
    for src in sugar_dir.rglob("*.log"):
        if not src.is_file():
            continue
        dst = s_out / "sugar-logs" / src.relative_to(sugar_dir)
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            data = src.read_bytes()
            dst.write_bytes(data[-200000:] if len(data) > 200000 else data)
        except OSError:
            pass


def run_one(idx, sess, args):
    """Execute one isolated Xvfb + dbus-run-session driver invocation."""
    name = f"{sess['tree']}-{sess['lang'][:5]}-r{sess['rep']}"
    s_out = Path(args.out).resolve() / name
    s_out.mkdir(parents=True, exist_ok=True)
    s_scratch = Path(args.scratch).resolve() / name
    home_dir, run_dir = s_scratch / "home", s_scratch / "run"
    for d in (home_dir, run_dir):
        os.makedirs(d, mode=0o700, exist_ok=True)
        os.chmod(d, 0o700)

    disp, timeout = 90 + idx, False
    xvfb_proc = xvfb_fh = drv_proc = drv_fh = None
    rc = err = parse_sha = None
    try:
        if sess.get("activity"):
            act_dir = Path(sess["activity"]).resolve()
            if (act_dir / "parse.py").is_file():
                parse_sha = _sha256(act_dir / "parse.py")
        else:
            sources = Path(args.sources).resolve()
            act_dir = home_dir / "Activities" / "Finance.activity"
            shutil.copytree(sources / "common", act_dir, dirs_exist_ok=True)
            parse_dst = act_dir / "parse.py"
            shutil.copy2(sources / sess["tree"] / "parse.py", parse_dst)
            parse_sha = _sha256(parse_dst)

        xvfb_bin = os.environ.get("XVFB_BIN", "Xvfb")
        xvfb_fh = (s_out / "xvfb.log").open("wb")
        xvfb_proc = subprocess.Popen([xvfb_bin, f":{disp}", "-screen", "0", "1200x900x24", "-nolisten", "tcp"], stdout=xvfb_fh, stderr=subprocess.STDOUT)
        sock, deadline = Path(f"/tmp/.X11-unix/X{disp}"), time.monotonic() + 10.0
        while not sock.exists():
            if xvfb_proc.poll() is not None:
                raise RuntimeError(f"Xvfb exited early with rc={xvfb_proc.returncode}")
            if time.monotonic() >= deadline:
                raise RuntimeError(f"Xvfb socket {sock} timed out")
            time.sleep(0.1)

        env = os.environ.copy()
        env.update({"HOME": str(home_dir), "XDG_RUNTIME_DIR": str(run_dir), "DISPLAY": f":{disp}", "LANG": sess["lang"], "LANGUAGE": "en", "PYTHONDONTWRITEBYTECODE": "1"})
        env.pop("LC_ALL", None); env.pop("NO_AT_BRIDGE", None)

        wrap = shlex.split(os.environ.get("DRIVER_WRAP", ""))
        cmd = [
            "dbus-run-session", "--", *wrap, sys.executable, "-B", str(Path(args.kit).resolve() / "driver.py"),
            "--activity", str(act_dir), "--out", str(s_out), "--cases", json.dumps(sess["cases"]),
        ]
        drv_fh = (s_out / "driver.log").open("wb")
        drv_proc = subprocess.Popen(cmd, env=env, start_new_session=True, stdout=drv_fh, stderr=subprocess.STDOUT)
        try:
            rc = drv_proc.wait(timeout=240)
        except subprocess.TimeoutExpired:
            timeout, err = True, "timeout"
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(drv_proc.pid, sig)
                    drv_proc.wait(timeout=3)
                    break
                except (ProcessLookupError, subprocess.TimeoutExpired):
                    pass
    except Exception as exc:
        err = f"{type(exc).__name__}: {exc}"
    finally:
        for fh in (drv_fh, xvfb_fh):
            if fh is not None:
                fh.close()
        if xvfb_proc is not None and xvfb_proc.poll() is None:
            xvfb_proc.terminate()
            try:
                xvfb_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                xvfb_proc.kill(); xvfb_proc.wait(timeout=5)
        _copy_sugar_logs(home_dir, s_out)
        shutil.rmtree(s_scratch, ignore_errors=True)

    res_path = s_out / "result.json"
    if parse_sha and res_path.is_file():
        try:
            rdata = json.loads(res_path.read_text(encoding="utf-8"))
            rdata["parse_sha256"] = parse_sha
            _atomic_write(res_path, json.dumps(rdata, indent=2))
        except Exception:
            pass
    return summarize_session(sess, s_out, rc, timeout, parse_sha, err)


def main():
    p = argparse.ArgumentParser(description="Run all Finance sessions sequentially.")
    p.add_argument("--sources", required=True); p.add_argument("--kit", required=True)
    p.add_argument("--out", required=True); p.add_argument("--scratch", required=True)
    p.add_argument("--label", required=True); p.add_argument("--sessions", default=None)
    args = p.parse_args()

    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    Path(args.scratch).resolve().mkdir(parents=True, exist_ok=True)
    collect_versions(out_dir, args.label)

    sessions = json.loads(Path(args.sessions).read_text(encoding="utf-8")) if args.sessions else default_sessions(args.kit)
    summaries, md_text = [], ""
    for idx, sess in enumerate(sessions):
        summaries.append(run_one(idx, sess, args))
        md_text = write_summaries(out_dir, args.label, summaries)

    sys.stdout.write(md_text)
    return 0 if all(s["has_result"] for s in summaries) else 1


if __name__ == "__main__":
    sys.exit(main())
