# NaTT (Nagoya Termination Tool, https://github.com/AkihisaYamada/NaTT) with
# Z3, for MTT 2.0 (backends/natt-local.sh). Built for the host's architecture
# (native on Apple silicon). Build: natt-docker/build.sh
FROM ocaml/opam:debian-12-ocaml-4.14 AS build
ARG NATT_COMMIT=eed88dbcdcd2b99083a4c6bf30100efc48ac62f4
RUN sudo apt-get update && sudo apt-get install -y --no-install-recommends git m4 pkg-config \
 && sudo rm -rf /var/lib/apt/lists/*
RUN opam install -y ocamlfind ocamlgraph re xml-light
RUN git clone https://github.com/AkihisaYamada/NaTT.git /home/opam/NaTT \
 && cd /home/opam/NaTT && git checkout "$NATT_COMMIT"
WORKDIR /home/opam/NaTT
RUN eval $(opam env) && make

FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends z3 coreutils \
 && rm -rf /var/lib/apt/lists/*
COPY --from=build /home/opam/NaTT/bin/NaTT.exe /usr/local/bin/NaTT.exe
WORKDIR /tmp
