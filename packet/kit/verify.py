#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""verify.py KIT: every file in KIT is listed in KIT/SHA256SUMS with its exact bytes, and nothing else is there."""
import hashlib
import sys
from pathlib import Path

kit = Path(sys.argv[1]).resolve()
want = {}
for line in (kit / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
    digest, name = line.split("  ", 1)
    want[name] = digest
have = {p.relative_to(kit).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in kit.rglob("*") if p.is_file() and p.name != "SHA256SUMS"}
bad = sorted(n for n in want.keys() | have.keys() if want.get(n) != have.get(n))
for n in bad:
    print("differs:", n, "listed", want.get(n), "found", have.get(n))
print(f"{len(have)} files, {len(bad)} differences")
sys.exit(1 if bad or not want else 0)
