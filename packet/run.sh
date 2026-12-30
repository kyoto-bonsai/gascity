#!/bin/bash
# run.sh OUT : atuinsh/atuin pull request 5092, the secret search of its base beside the one of its head, on the same made-up texts.
#   mkset.py makes the texts from the pattern tables of the two trees, compare.rs is built against each tree and writes its answers,
#   cmp.py compares the answers. variants.py makes two changed copies of head, for controls only. Then the project's own tests at head.
# TRIPLE names the Rust system. On Windows the programs run under an ordinary account made for this job (account.ps1).
# Everything comes from public sources by commit or sha256. All keys are made up in the run. Nothing is pushed or posted.
set -u
B=8a3f630ca606163f9771dfc55af6b4fab476525b BT=d65699a077a5ed1c737e642f6a2282e1edfb14fd H=9ca90e3e88a843d51717ad5268d0c57655d266f8 HT=a8fef6cfe113bfb47f271658990c2b64863ab76d
SRC=https://github.com/atuinsh/atuin.git RUST=1.101.0 EVERY=50
SET=5f59e39da9bd0e5b396de3fa3cbd6a7951e79b0fea57da9ce0908fa00af06bd7 CASES=506e27affd7752469b405be75d6c74cdb8e087dc750e14bcba8084ef1882f155
case "$(uname -s)" in MINGW*|MSYS*) WIN=1 X=.exe;; *) WIN= X=;; esac
sha(){ if command -v sha256sum > /dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | tr -d '\\\r' | cut -c1-64; }
say(){ echo "$(date -u +%FT%TZ) $*" | tee -a "$L/summary.txt"; }
end(){ say "$1"; exit "$2"; }
nat(){ if [ -n "$WIN" ]; then cygpath -m "$1"; else echo "$1"; fi; }
tree(){ # tree NAME COMMIT TREE REF
  git init -q "$D/$1" && git -C "$D/$1" config core.longpaths true && git -C "$D/$1" fetch -q --depth 1 "$SRC" "$4" || end "STOPPED: no source for $1" 1
  [ "$(git -C "$D/$1" rev-parse FETCH_HEAD)" = "$2" ] || end "STOPPED: $4 is now $(git -C "$D/$1" rev-parse FETCH_HEAD), not $2" 3
  git -C "$D/$1" -c core.autocrlf=false checkout -q --detach FETCH_HEAD || end "STOPPED: no tree for $1" 1
  [ "$(git -C "$D/$1" rev-parse 'HEAD^{tree}')" = "$3" ] || end "STOPPED: another tree at $1" 1; }
state(){ for c in base head; do say "$1, $c: commit $(git -C "$D/$c" rev-parse HEAD) tree $(git -C "$D/$c" rev-parse 'HEAD^{tree}'), changed files $(git -C "$D/$c" status --porcelain --untracked-files=no | wc -l | tr -d ' '), added $(git -C "$D/$c" ls-files -o --exclude-standard | tr '\n' ' ')"; done
  for f in "$D"/bin/* "$D/set/input.bin" "$D/set/cases.tsv"; do say "$1: $(sha "$f") ${f##*/}"; done; }
machine(){ { uname -a; [ -z "$WIN" ] || cmd //c ver; [ "$(uname -s)" != Darwin ] || { sw_vers; sysctl -n machdep.cpu.brand_string hw.ncpu hw.memsize; }; head -4 /etc/os-release 2>/dev/null; grep -m1 'model name' /proc/cpuinfo; echo "image ${ImageOS:-} ${ImageVersion:-}"; df -h "$D" | tail -1; } > "$1" 2>&1; cat "$1"; }
ask(){ # ask NAME PROGRAM [EVERY] : one process, its answers in $D/ans/NAME.bin
  local r; (cd "$D/ans" && "$D/bin/$2$X" "$(nat "$D/set/input.bin")" "$(nat "$D/ans/$1.bin")" ${3:-}) > "$L/ask-$1.txt" 2> "$D/ans/$1.err"; r=$?
  say "ask $1: exit $r; $(tr -d '\r' < "$L/ask-$1.txt" | tr '\n' ';') answers sha256 $(sha "$D/ans/$1.bin")"; }
rows(){ # the programs; stderr is kept back, only its own two kinds of lines are counted
  local e="$D/ans/print.err" r n; mkdir -p "$D/ans"
  ask base base; ask base-again base; ask head head; ask plant plant; ask print print $EVERY
  tr -d '\r' < "$e" | awk '/^COUNTED/{c=1} /^MATCHER BUILT/{print (c?"after":"before") " the first counted text: " $0} /^NEW SEARCH/{n[c+0]++} END{print "texts through the new search: before the counted texts " n[0]+0 ", counted " n[1]+0}' > "$L/matcher.txt"
  while read -r n; do say "print: $n"; done < "$L/matcher.txt"
  (cd "$D/head/crates/atuin-common" && "$D/bin/tests$X" secrets) > "$L/tests-head.txt" 2>&1; r=$?
  say "tests at head, filter secrets: exit $r; $(tr -d '\r' < "$L/tests-head.txt" | grep '^test result' | head -1)"; say "ROWS DONE"; }

if [ "${1:-}" = --rows ]; then # Windows, as the ordinary account
  . /c/d/env.sh
  { id; for q in /groups /priv; do MSYS_NO_PATHCONV=1 /c/Windows/System32/whoami.exe $q; done; } 2>&1 | tr -d '\r' > "$L/account.txt"
  grep -q 'S-1-5-32-544' "$L/account.txt" && end "STOPPED: the account is an administrator" 1
  grep -q 'S-1-16-8192' "$L/account.txt" || end "STOPPED: the account does not run at the medium integrity level" 1
  say "the programs run as an ordinary account: not in S-1-5-32-544 (administrators), integrity S-1-16-8192 (medium)"
  rows; exit 0
fi

O=${1:?out folder}; P0=$(cd "$(dirname "$0")" && pwd -P); : "${TRIPLE:?}"; mkdir -p "$O"; O=$(cd "$O" && pwd -P); D=/tmp/a5092 T=/tmp/a5092-target; [ -z "$WIN" ] || D=/c/d T=/c/t
mkdir "$O/log" "$O/programs" || exit 1; [ ! -e "$D" ] && [ ! -e "$T" ] || { echo "STOPPED: $D or $T is not free"; exit 1; }
mkdir -p "$T" "$D"/{home,tmp,log,packet,bin,ans} || exit 1; D=$(cd "$D" && pwd -P); T=$(cd "$T" && pwd -P); L=$D/log P=$D/packet; cp "$P0"/*.py "$P0"/*.rs "$P0"/*.sh "$P0"/*.ps1 "$P/"
finish(){ [ -z "$WIN" ] || powershell -NoProfile -ExecutionPolicy Bypass -File "$(nat "$P/account.ps1")" remove
  (cd "$L" && find . -type f ! -name SHA256SUMS | LC_ALL=C sort | while read -r f; do echo "$(sha "$f")  $f"; done > SHA256SUMS)
  cp -R "$L"/. "$O/log/"; echo "sha256 of SHA256SUMS: $(sha "$L/SHA256SUMS")"; }; trap finish EXIT
machine "$L/machine.txt"; for f in "$P"/*; do say "$(sha "$f") ${f##*/}"; done
if [ -n "$WIN" ]; then # the account comes first, so that a machine that refuses it stops here
  G=$(cygpath -m /) PS="powershell -NoProfile -ExecutionPolicy Bypass -File $(nat "$P/account.ps1")"
  export ACCOUNT_PW="Aa1!$(od -An -N8 -tx1 /dev/urandom | tr -d ' \n')"
  $PS make "$G" > "$L/account-made.txt" 2>&1; r=$?; cat "$L/account-made.txt"; [ $r = 0 ] || end "STOPPED: no ordinary account, exit $r" 4
fi
PY=$(command -v python3 || command -v python) || end "STOPPED: no Python" 1; "$PY" -I -c 'import sys; sys.exit(sys.version_info < (3, 8))' || { PY=$(command -v python); "$PY" -I -c 'import sys; sys.exit(sys.version_info < (3, 8))' || end "STOPPED: no Python 3.8 or later" 1; }
py(){ local f=$1; shift; MSYS_NO_PATHCONV=1 "$PY" -I -X utf8 "$(nat "$P/$f")" "$@"; }
say "$("$PY" -I --version | tr -d '\r')"
git config --global --add safe.directory '*'
tree head $H $HT refs/pull/5092/head; tree base $B $BT $B
git -C "$D/base" fetch -q --depth 1 "$SRC" $H && git -C "$D/base" diff --stat $B $H | tee "$L/base-to-head.txt"
py mkset.py "$(nat "$D/base")" "$(nat "$D/head")" "$(nat "$D/set")" > "$L/set.txt" 2>&1; r=$?; cat "$L/set.txt"
[ $r = 0 ] && [ "$(sha "$D/set/input.bin")" = $SET ] && [ "$(sha "$D/set/cases.tsv")" = $CASES ] || end "STOPPED: another set of texts, exit $r" 1
say "the texts: input.bin $SET, cases.tsv $CASES"

if ! command -v rustup > /dev/null; then # the hosted machine brings none
  case $TRIPLE in
  aarch64-unknown-linux-gnu) S=e3853c5a252fca15252d07cb23a1bdd9377a8c6f3efa01531109281ae47f841c;;
  aarch64-pc-windows-msvc) S=de9f7d29ccd39efa59a3dda3ec363b396e09b92681229b9b8f6aaa4c84285e9c;;
  x86_64-pc-windows-msvc) S=88d8258dcf6ae4f7a80c7d1088e1f36fa7025a1cfd1343731b4ee6f385121fc0;;
  x86_64-apple-darwin) S=9c331076f62b4d0edeae63d9d1c9442d5fe39b37b05025ec8d41c5ed35486496;;
  x86_64-unknown-linux-gnu) S=20a06e644b0d9bd2fbdbfd52d42540bdde820ea7df86e92e533c073da0cdd43c;;
  *) end "STOPPED: no pinned rustup for $TRIPLE" 1;; esac
  curl -sSfL --retry 5 -o "$T/rustup-init$X" "https://static.rust-lang.org/rustup/archive/1.28.2/$TRIPLE/rustup-init$X" && [ "$(sha "$T/rustup-init$X")" = $S ] || end "STOPPED: no rustup-init" 1
  chmod +x "$T/rustup-init$X"; "$T/rustup-init$X" -y --no-modify-path --profile minimal --default-toolchain none > "$L/rustup-init.txt" 2>&1 || end "STOPPED: rustup-init" 1
  export PATH="$HOME/.cargo/bin:$PATH"
fi
TC=$RUST-$TRIPLE; rustup toolchain install "$TC" --profile minimal --no-self-update --force-non-host > "$L/toolchain.txt" 2>&1 || { tail -5 "$L/toolchain.txt"; end "STOPPED: no Rust $TC" 1; }
rustc "+$TC" -vV | tr -d '\r' | tee "$L/rustc.txt"; say "$(tr '\n' ';' < "$L/rustc.txt")"
export CARGO_TARGET_DIR; CARGO_TARGET_DIR=$(nat "$T/out")
build(){ # build NAME TREE : the same compare.rs, laid into the tree as an example of atuin-common
  local r; mkdir -p "$D/$2/crates/atuin-common/examples"; cp "$P/compare.rs" "$D/$2/crates/atuin-common/examples/compare.rs"
  (cd "$D/$2" && cargo "+$TC" build --release --locked -p atuin-common --example compare) > "$L/build-$1.txt" 2>&1; r=$?
  [ $r = 0 ] || { tail -30 "$L/build-$1.txt"; end "STOPPED: build $1, exit $r" 1; }
  cp "$T/out/release/examples/compare$X" "$D/bin/$1$X"; say "built $1: $(sha "$D/bin/$1$X")"; }
build base base; build head head
for v in plant print; do mkdir "$D/head-$v"; tar -C "$D/head" --exclude=.git -cf - . | tar -C "$D/head-$v" -xf -; py variants.py $v "$(nat "$D/head-$v")" || end "STOPPED: no copy for $v" 1; build $v head-$v; done
[ "$(for v in base head plant print; do sha "$D/bin/$v$X"; done | sort -u | wc -l | tr -d ' ')" = 4 ] || end "STOPPED: two of the four programs are the same" 1
(cd "$D/head" && cargo "+$TC" test --locked -p atuin-common --lib --no-run) > "$L/build-tests.txt" 2>&1; r=$?; tail -2 "$L/build-tests.txt"
t=$(tr -d '\r' < "$L/build-tests.txt" | sed -n 's/.*Executable.*(\(.*\)).*/\1/p' | tail -1 | tr '\\' '/')
if [ $r = 0 ] && [ -n "$t" ]; then [ -z "$WIN" ] || t=$(cygpath -u "$t"); cp "$t" "$D/bin/tests$X"; say "built the tests of head: $(sha "$D/bin/tests$X")"; else say "the tests of head: NOT BUILT, exit $r"; fi
state "before the rows"
if [ -z "$WIN" ]; then rows
else
  MSYS_NO_PATHCONV=1 icacls.exe 'C:\d' /grant 'rowuser:(OI)(CI)M' /T /Q > "$L/icacls.txt" 2>&1
  { echo "D=/c/d L=/c/d/log P=/c/d/packet"; echo "export PATH='/usr/bin:/mingw64/bin:/c/Windows/System32:/c/Windows' HOME=/c/d/home USERNAME=rowuser USERPROFILE='C:\\d\\home' LOCALAPPDATA='C:\\d\\home' APPDATA='C:\\d\\home' TMP='C:\\d\\tmp' TEMP='C:\\d\\tmp'"; } > "$D/env.sh"
  $PS rows "$G"; say "the part under the ordinary account: exit $?"; cat "$D/tmp/rows-out.txt" "$D/tmp/rows-err.txt"
fi
state "after the rows"
c(){ local n=$1; shift; py cmp.py "$@" > "$L/cmp-$n.txt" 2>&1; local r=$?; say "$n: exit $r; $(grep TABLE "$L/cmp-$n.txt" | tr -d '\r' | tr '\n' ' ')"; }
s=$(nat "$D/set") a=$(nat "$D/ans")
c base-against-base diff "$s/cases.tsv" "$a/base.bin" "$a/base-again.bin" none
c base-against-head diff "$s/cases.tsv" "$a/base.bin" "$a/head.bin"
c base-against-planted-fault diff "$s/cases.tsv" "$a/base.bin" "$a/plant.bin" some
c controls-base controls "$s/cases.tsv" "$s/input.bin" "$a/base.bin"; c controls-head controls "$s/cases.tsv" "$s/input.bin" "$a/head.bin"
cp "$P"/* "$D"/bin/* "$O/programs/"
if [ "$TRIPLE" = x86_64-unknown-linux-gnu ]; then # what a second person needs to run a case and a control without a network
  tar -C "$D" -czf "$O/programs/set.tgz" set; tar -C "$D" --exclude=.git -czf "$O/programs/trees.tgz" base head; tar -C "$D/ans" -czf "$O/programs/answers.tgz" base.bin head.bin plant.bin print.bin; fi
(cd "$O/programs" && find . -type f ! -name SHA256SUMS | LC_ALL=C sort | while read -r f; do echo "$(sha "$f")  $f"; done > ../sums && mv ../sums SHA256SUMS); say "programs: sha256 of their SHA256SUMS $(sha "$O/programs/SHA256SUMS")"
grep -q 'ROWS DONE' "$L/summary.txt" && [ "$(grep -c 'ask .*: exit 0;.*ANSWERS DONE' "$L/summary.txt")" = 5 ] || end "STOPPED: the rows did not come to their end" 1
end end 0
