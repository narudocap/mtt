#!/bin/bash
# Build the muterm:local image (linux/amd64) from the Dockerfile next to this
# script and the MU-TERM folder (MUTERM_DIR, required: MU-TERM's Linux
# x86-64 distribution). Requires Colima (or another Docker engine) running.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
src=${MUTERM_DIR:?set MUTERM_DIR to the MU-TERM folder}
parent=$(dirname "$src"); base=$(basename "$src")
# The Dockerfile copies "muterm-61/"; rename on the fly if the folder differs.
# bsdtar: no macOS xattrs (the daemon rejects com.apple.provenance), -s renames.
tar --no-xattrs --no-mac-metadata -s "|^$base|muterm-61|" -cf - -C "$here" Dockerfile -C "$parent" "$base" \
  | DOCKER_BUILDKIT=0 docker build --platform linux/amd64 -t muterm:local -
