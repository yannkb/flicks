#!/bin/sh
# Builds `flicks` as one static program for Linux on x86-64, from a Mac with nix: `scripts/linux.sh OUT [CPU]`.
# CPU is a name that clang knows, such as `silvermont` for an old Atom; `x86-64` runs everywhere.
set -eu
dir=$(cd "$(dirname "$1")" && pwd)
out=$dir/$(basename "$1")
cpu=${2:-x86-64}
here=$(cd "$(dirname "$0")/.." && pwd)
nixpkgs=${NIXPKGS:-nixpkgs}
get() { nix build --no-link --print-out-paths "$@"; }
lld=$(get "$nixpkgs#lld")
musl=$(get --system x86_64-linux "$nixpkgs#pkgsStatic.musl^out")
headers=$(get --system x86_64-linux "$nixpkgs#pkgsStatic.musl^dev")
gcc=$(get --system x86_64-linux "$nixpkgs#pkgsStatic.stdenv.cc.cc^out")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/root/usr/lib"
ln -s "$headers/include" "$work/root/usr/include"
ln -s "$musl"/lib/* "$gcc"/lib/gcc/*/*/crtbegin.o "$gcc"/lib/gcc/*/*/crtbeginT.o "$gcc"/lib/gcc/*/*/crtend.o "$gcc"/lib/gcc/*/*/libgcc.a "$work/root/usr/lib/"
printf '!<arch>\n' >"$work/root/usr/lib/libgcc_eh.a" # empty: nothing unwinds through C
ln -s usr/lib "$work/root/lib"
# A copy, whose AWS-LC is that of Linux.
rsync -a --exclude client/vendor "$here/" "$work/blood/"
cd "$work/blood"
sh scripts/awslc.sh Linux-x86_64
PATH="$lld/bin:$PATH" BLOOD_CPU=$cpu BLOOD_MUSL_SYSROOT="$work/root" blood build flicks --release --target x86_64-unknown-linux-musl -o "$out"
