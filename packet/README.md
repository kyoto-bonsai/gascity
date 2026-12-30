# atuin pull request 5092: does the new secret search answer like the old one?

Five hosted systems at once: windows-2025, windows-11-arm, macos-15-intel, ubuntu-24.04-arm, and ubuntu-24.04 as the control. Base 8a3f630c beside head 9ca90e3e, Rust 1.101.0 (the version the project pins), `--locked`, only `atuin-common`.

- `workflow.yml` goes to `.github/workflows/`, the whole folder to `packet/` at the root of the branch `hostrow-atuin5092-20261230`.
- `run.sh OUT` does all of it: sources by commit and tree sum, the texts, the builds, the rows, the comparison. On Windows the programs run under an ordinary account (`account.ps1`).
- `mkset.py` reads the pattern tables of both trees and makes 105,553 texts from them. Every key is made up in the run, by pattern, from a fixed start number: the texts are the same on every system, and their sums are checked before the first row. No whole key stands in this folder.
- `compare.rs` is one source file, built once against each tree. It asks `contains_secret` and `redact` about each text and writes the answers as bytes. Five short warm-up texts go first, because head answers the first four of a process in the old way.
- `cmp.py` compares the answers. It uses no code of the project and names a case only by number, kind, beginning number and position.
- Controls: base against base; a copy of head whose matcher forgets two beginnings, which must be found; texts without a key; and a copy of head that prints which matcher was built and that texts go through it (`variants.py`).
- `nix.sh` is a separate job: one try of the project's own nix build at head. It may fail without touching the rest.
- Results: the artifacts `<os>-logs` (summary.txt first) and `<os>-programs`. The one of ubuntu-24.04 also holds the texts, both source trees and the answers.
- Exit 3: the pull request has a newer head, nothing ran. Exit 4: the machine gave no ordinary account.
