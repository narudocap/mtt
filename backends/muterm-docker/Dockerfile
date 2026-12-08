# MU-TERM 5.0 (Linux x86-64 GHC binary) in an amd64 container.
# Build with ./build.sh (it streams this Dockerfile plus the MU-TERM folder
# /Users/duran/software/muterm-61 as the build context).
#
# MU-TERM needs libffi.so.7 (not in bookworm, which ships libffi8), so the
# base is Debian 11 (bullseye, glibc 2.31; MU-TERM needs glibc >= 2.29).
FROM --platform=linux/amd64 debian:bullseye-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends libgmp10 libffi7 libatomic1 libstdc++6 z3 \
 && rm -rf /var/lib/apt/lists/*

# MU-TERM calls its helpers as ./yices, ./timelimit, ./z3, ... so it must run
# with the MU-TERM folder as the working directory.
COPY muterm-61/ /opt/muterm/
RUN chmod 755 /opt/muterm/* \
 && ln -s /usr/bin/z3 /opt/muterm/z3

WORKDIR /opt/muterm
ENTRYPOINT ["/opt/muterm/muterm"]
