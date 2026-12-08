#!/bin/sh
# Variant of build-se.sh: the same experimental Maude + Maude-SE (alpha166+se),
# but linked against a Yices 2.6.5 built WITH MCSAT, installed in YICES_MCSAT
# (configure --enable-mcsat, with libpoly), so that metaSmtCheck(..., 'QF_NIA, ...) works
# (yices_default_config_for_logic gives an MCSAT context for QF_NIA; QF_LIA
# keeps the default DPLL(T) solver).  The installed libyices.2.dylib and the
# libpoly it needs have absolute install names, so the binary finds them
# without DYLD_LIBRARY_PATH.
#
# Usage:  MAUDE_REPO=... YICES_MCSAT=... DEST=... sh build-se-mcsat.sh WORKDIR
#   MAUDE_REPO   a clone of Maude's repository with commit 03a03e5 (experimental8)
#   YICES_MCSAT  the prefix where Yices with MCSAT is installed (include/, lib/)
#   DEST         where the binary is installed
#   WORKDIR is created if needed; WORKDIR/maude-src gets the source tree:
#     - experimental8 (commit 03a03e5) exported from MAUDE_REPO
#       with git archive (the repository is not modified);
#     - Maude-SE v0.0.4's src/Extension (git clone into WORKDIR/maude-se);
#     - experimental8-tracked.patch (patch -p0) and extension-changes.patch
#       (patch -p1 from src/), as in README.
#   The binary is WORKDIR/maude-src/Out/src/Main/maude; it is installed in
#   DEST with the .maude
#   files of src/Main and smt-check.maude.
set -e
W=${1:?usage: build-se-mcsat.sh WORKDIR}
HERE=$(cd "$(dirname "$0")" && pwd)
YICES=${YICES_MCSAT:?set YICES_MCSAT to the prefix of Yices with MCSAT}
DEST=${DEST:?set DEST to the folder where the binary is installed}
MAUDE_REPO=${MAUDE_REPO:?set MAUDE_REPO to a clone of Maude with commit 03a03e5}
mkdir -p "$W"; W=$(cd "$W" && pwd)

if [ ! -d "$W/maude-src" ]; then
  mkdir "$W/maude-src"
  git -C "$MAUDE_REPO" archive 03a03e5 | tar -x -C "$W/maude-src"
  [ -d "$W/maude-se" ] || git clone -q https://github.com/maude-se/maude-se.git "$W/maude-se"
  git -C "$W/maude-se" checkout -q v0.0.4
  cp -R "$W/maude-se/src/Extension" "$W/maude-src/src/"
  (cd "$W/maude-src" && patch -p0 < "$HERE/experimental8-tracked.patch")
  (cd "$W/maude-src/src" && patch -p1 < "$HERE/extension-changes.patch")
fi

cd "$W/maude-src"
export PATH="$(brew --prefix bison)/bin:$(brew --prefix flex)/bin:$PATH"
B=$(brew --prefix)
autoreconf -i
rm -rf Out && mkdir Out && cd Out
# yices-mcsat first, so that its yices.h (2.6.5) and libyices (MCSAT) win over Homebrew's 2.7
../configure --with-smt=yices2 \
  CPPFLAGS="-I$YICES/include -I$B/include" \
  LDFLAGS="-L$YICES/lib -L$B/lib -pthread" \
  CXXFLAGS="-O2 -std=c++17"
make -j8
otool -L src/Main/maude | grep yices
otool -L src/Main/maude | grep -q "$YICES/lib/libyices.2.dylib"

mkdir -p "$DEST"
rm -f "$DEST/maude"        # never overwrite a signed binary in place
cp src/Main/maude "$DEST/maude"
cp ../src/Main/*.maude ../src/Main/maude.sty "$DEST/" 2>/dev/null || cp ../src/Main/*.maude "$DEST/"
cp "$HERE/smt-check.maude" "$DEST/"
ls "$DEST"
