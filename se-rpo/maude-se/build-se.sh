#!/bin/sh
set -e
export PATH="$(brew --prefix bison)/bin:$(brew --prefix flex)/bin:$PATH"
B=$(brew --prefix)
autoreconf -i
rm -rf Out && mkdir Out && cd Out
../configure --with-smt=yices2 CPPFLAGS="-I$B/include" LDFLAGS="-L$B/lib -pthread" CXXFLAGS="-O2 -std=c++17"
make -j8
