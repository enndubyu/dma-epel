#!/bin/bash
# Create only the stable, architecture-independent SRPM from checked-in sources.
set -euo pipefail
packaging=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
mkdir -p -- "${1:-$PWD/srpms}"
output=$(cd -- "${1:-$PWD/srpms}" && pwd)
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
mkdir -p "$scratch"/{SPECS,SOURCES,SRPMS}
cp "$packaging/dma.spec" "$scratch/SPECS/"
cp "$packaging/"{*.tar.gz,*.patch,*.service,*.timer,*.te,*.fc} "$scratch/SOURCES/"
python3 "$packaging/../git/update-changelog.py" "$scratch/SPECS/dma.spec" "$packaging"
rpmbuild --define 'dist %{nil}' --define "_topdir $scratch" -bs "$scratch/SPECS/dma.spec"
cp "$scratch"/SRPMS/*.src.rpm "$output/"
