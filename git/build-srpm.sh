#!/bin/bash
# Refresh master once, then create an immutable, architecture-independent SRPM.
set -euo pipefail
packaging=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
mkdir -p -- "${1:-$PWD/srpms}"
output=$(cd -- "${1:-$PWD/srpms}" && pwd)
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
git clone --quiet --branch master --single-branch \
    "${DMA_GIT_REPO:-https://github.com/corecode/dma.git}" "$scratch/upstream"
commit=$(git -C "$scratch/upstream" rev-parse HEAD)
count=$(git -C "$scratch/upstream" rev-list --count HEAD)
base=$(tr -d '\r\n' < "$scratch/upstream/VERSION")
base=${base#v}
[[ $commit =~ ^[0-9a-f]{40}$ && $count =~ ^[0-9]+$ && $base =~ ^[0-9]+(\.[0-9]+)*$ ]] || {
    echo 'Unsupported upstream version or Git metadata; review version mapping.' >&2
    exit 1
}
top=$scratch/rpmbuild
mkdir -p "$top"/{SOURCES,SPECS,SRPMS}
python3 "$packaging/refresh-snapshot.py" "$packaging/dma-git.spec" \
    "$top/SPECS/dma-git.spec" "$commit" "$count" "$base"

git -C "$scratch/upstream" archive --format=tar.gz --prefix="dma-$commit/" \
    "$commit" > "$top/SOURCES/dma-$commit.tar.gz"
cp "$packaging"/dma-queue.{service,timer} "$packaging"/dma-git.{te,fc} "$top/SOURCES/"
python3 "$packaging/update-changelog.py" "$top/SPECS/dma-git.spec" "$packaging"
rpmbuild --define "_topdir $top" --define 'dist %{nil}' -bs "$top/SPECS/dma-git.spec"
cp "$top"/SRPMS/*.src.rpm "$output/"
printf 'master=%s count=%s version=%s^git%s.g%s\n' "$commit" "$count" "$base" "$count" "${commit:0:12}"
