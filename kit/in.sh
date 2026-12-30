#!/bin/bash
# in.sh : runs inside golang:1.27.3-trixie, the image the project's go/utils/devbuild/build.sh names.
# The first part of the project's release script installs its tools and fills its tables of compilers and flags; it is run from the source as it is.
set -eo pipefail
export OS_ARCH_TUPLES=$T; R=/src/head/utils/publishrelease/buildindocker.sh
n=$(grep -n '^platform_cgo_ldflags\["windows-amd64"\]' "$R" | cut -d: -f1); head -n "$n" "$R" | sed 's|^cd /src$|cd /src/head|' > /tmp/tools.sh
trap 'r=$?; [ $r = 0 ] || { echo "--- ended with $r; last lines of the tool setup"; tail -30 /tmp/tools.log; }; exit $r' EXIT
. /tmp/tools.sh > /tmp/tools.log 2>&1
echo "tools ready after $SECONDS s"; sha256sum /optcross.tar.xz /icustatic.tar.xz
os=${T%-*}; arch=${T#*-}; x=; if [ "$os" = windows ]; then x=.exe; fi
go version; F="${platform_go_ldflags[$T]}"; G=icu_static,timetzdata
echo "CC=${platform_cc[$T]} | CGO_LDFLAGS=${platform_cgo_ldflags[$T]} | -ldflags=$F | -tags=$G -trimpath"
run() { CGO_ENABLED=1 GOOS=$os GOARCH=$arch CC="${platform_cc[$T]}" CXX="${platform_cxx[$T]}" AS="${platform_as[$T]}" CGO_LDFLAGS="${platform_cgo_ldflags[$T]}" go "$@"; }
for s in base head; do
  cd /src/$s; mkdir -p /out/$s; grep -E '^go ' go.mod; grep 'Version = ' cmd/dolt/doltversion/version.go; t0=$SECONDS
  run build -ldflags="$F" -tags="$G" -trimpath -o "/out/$s/dolt$x" ./cmd/dolt/; echo "$s dolt built in $((SECONDS - t0)) s"
done
t0=$SECONDS; run test -c -vet=off -ldflags="$F" -tags="$G" -trimpath -o "/out/head/nbs.test$x" ./store/nbs/; echo "head test program of store/nbs built in $((SECONDS - t0)) s"
go version -m /out/base/dolt$x /out/head/dolt$x | grep -E '^/out|build.*(GOOS|GOARCH|tags)|file-locks'
