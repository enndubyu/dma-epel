#!/bin/bash
# Run inside the builder to generate both source packages for all targets.
set -euo pipefail
packaging=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
mkdir -p -- "${1:-$PWD/srpms}"
output=$(cd -- "${1:-$PWD/srpms}" && pwd)
bash "$packaging/stable/build-srpm.sh" "$output"
bash "$packaging/git/build-srpm.sh" "$output"
