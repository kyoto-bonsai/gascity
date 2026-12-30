#!/bin/bash
# nix.sh OUT : one try of the project's own nix build at the head of pull request 5092, with the nix of the Ubuntu archive.
set -u
H=9ca90e3e88a843d51717ad5268d0c57655d266f8; mkdir -p "$1/log"; L=$(cd "$1/log" && pwd -P); D=/tmp/a5092nix; mkdir "$D" || exit 1
exec > >(tee "$L/nix.txt") 2>&1
sudo apt-get update -q > /dev/null && sudo apt-get install -y -q nix-bin > "$L/apt.txt" 2>&1 || { echo "STOPPED: no nix"; exit 1; }
nix --version; git init -q "$D/head" && git -C "$D/head" fetch -q --depth 1 https://github.com/atuinsh/atuin.git $H && git -C "$D/head" checkout -q --detach FETCH_HEAD || { echo "STOPPED: no source"; exit 1; }
git -C "$D/head" rev-parse HEAD 'HEAD^{tree}'; rm -rf /tmp/a5092nix/head/.git
sudo timeout 2700 nix --extra-experimental-features 'nix-command flakes' build "path:$D/head#atuin" -o "$D/result" > "$L/nix-build.txt" 2>&1; r=$?
echo "nix build: exit $r"; tail -5 "$L/nix-build.txt"; [ $r != 0 ] || { readlink "$D/result"; "$D/result/bin/atuin" --version; }
exit $r
