#!/bin/sh
# Puts AWS-LC (TLS and P-256) into client/vendor/awslc, for the machine this runs on, or the one given
# (`Linux-x86_64`). Run it once in a fresh clone.
set -eu
version=5.19.0-1
case "${1:-$(uname -s)-$(uname -m)}" in
    Darwin-arm64) name=macos-arm64 sum=b9ff7f1cbf1bcceb60e4c78c48d214957379593a1989ffe4d21de87d210dc942 ;;
    Darwin-x86_64) name=macos-x64 sum=0b509892ec98da081c8aec08920946c6ee58481eacd02bcea743ccd49e6dc981 ;;
    Linux-aarch64) name=linux-arm64 sum=8d3902b923943a9a4cf76be7bf098371cb8715a414f749769859d94f01a56699 ;;
    Linux-x86_64) name=linux-x64 sum=eca8d3abe9fdde789e2a13c6585b7289cbd0a63378c9756216a3efc41cf80597 ;;
    *) echo "no AWS-LC for this machine" >&2; exit 1 ;;
esac
into=$(cd "$(dirname "$0")/.." && pwd)/client/vendor
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
curl -fsSL -o "$work/a.tar.gz" "https://github.com/anomalyco/awslc/releases/download/v$version/awslc-$version-$name.tar.gz"
[ "$(shasum -a 256 "$work/a.tar.gz" | cut -d' ' -f1)" = "$sum" ] || { echo "AWS-LC: wrong checksum" >&2; exit 1; }
tar -xzf "$work/a.tar.gz" -C "$work"
rm -rf "$into/awslc"
mkdir -p "$into"
mv "$work/awslc-$version-$name" "$into/awslc"
echo "AWS-LC $version for $name is in $into/awslc"
