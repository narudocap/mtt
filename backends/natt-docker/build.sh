#!/bin/bash
# Build the NaTT image MTT uses (NATT_IMAGE, default natt:local).
set -euo pipefail
cd "$(dirname "$0")"
docker build -t "${NATT_IMAGE:-natt:local}" .
