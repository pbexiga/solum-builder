#!/bin/sh
# solum-engine, built the same way everywhere: the Docker image and `make mac-app` run this, so
# Eigen's version and checksum and the compiler's flags live here only. Puts the libraries in
# PREFIX/lib, with Eigen's release kept in WORKDIR. On x86-64 there are two builds: one for any
# processor and one for AVX2 (most since 2013); the first says which to use.
#   build.sh PREFIX WORKDIR         for this computer
#   build.sh PREFIX WORKDIR wasm    solum-engine.wasm, for browsers (needs Emscripten's em++)
#   CXX   the C++20 compiler (default: g++ on Linux, clang++ on a Mac)
# Needs that compiler, curl and tar. Eigen is headers only: nothing of it ships but compiled code.
set -eu
export LC_ALL=C  # the order the source is read in for its checksum

EIGEN_VERSION=3.4.0  # the engine's figures were measured with it
EIGEN_SHA256=8586084f71f9bde545ee7fa6d00288b264a2b7ac3607b974e54d13e7162c1c72
EIGEN_URL="https://gitlab.com/libeigen/eigen/-/archive/$EIGEN_VERSION/eigen-$EIGEN_VERSION.tar.gz"
# Fused multiply-add stays on, unlike our ngspice (D-327): the engine is held to ngspice by
# tolerance. psabi: gcc's note that vectors are passed another way without AVX (never between files).
FLAGS="-std=c++20 -O3 -fno-math-errno -fno-trapping-math -ffp-contract=fast
  -fvisibility=hidden -Wall -Wextra -Wno-psabi -DEIGEN_MPL2_ONLY -DNDEBUG"

[ $# -eq 2 ] || [ "$#:${3:-}" = 3:wasm ] || { echo "usage: $0 PREFIX WORKDIR [wasm]" >&2; exit 2; }
HERE="$(cd "$(dirname "$0")" && pwd)"
PREFIX="$1"
WORK="$2"
mkdir -p "$WORK" "$PREFIX/lib"
TARBALL="$WORK/eigen-$EIGEN_VERSION.tar.gz"

# as in scripts/ngspice_build.sh: macOS's sha256sum isn't GNU's
if command -v shasum >/dev/null; then sha() { shasum -a 256 "$@"; }; else sha() { sha256sum "$@"; }; fi
[ -f "$TARBALL" ] || curl --fail --silent --show-error --location --output "$TARBALL" "$EIGEN_URL"
[ "$(sha "$TARBALL" | cut -d' ' -f1)" = "$EIGEN_SHA256" ] || {
  rm -f "$TARBALL"
  echo "eigen-$EIGEN_VERSION.tar.gz isn't the file expected (checksum); nothing was built. Run it again." >&2
  exit 1
}
EIGEN="$WORK/eigen-$EIGEN_VERSION"
[ -d "$EIGEN/Eigen" ] || tar -xzf "$TARBALL" -C "$WORK"

# The source's checksum goes in the library, so a stale one can be told (solum/realtime/native.py).
SOURCE="$(cd "$HERE" && cat solum_engine.h build.sh src/*.h src/*.cpp | sha | cut -d' ' -f1)"

case "$(uname -s)" in
  Darwin) EXT=dylib; CXX="${CXX:-clang++}"; NAME="-install_name @rpath/" ;;
  *) EXT=so; CXX="${CXX:-g++}"; NAME="-Wl,-soname," ;;
esac

JOBS="$(nproc 2>/dev/null || sysctl -n hw.ncpu)"

compile() {  # compile BUILD-NAME [flags...]: the source's objects, in $objects
  name="$1"; shift
  objects="$WORK/$name"
  rm -rf "$objects" && mkdir -p "$objects"
  # shellcheck disable=SC2086
  (cd "$HERE/src" && ls ./*.cpp) | xargs -P "$JOBS" -I{} "$CXX" $FLAGS "$@" -isystem "$EIGEN" \
    "-DSOLUM_ENGINE_BUILD=\"$name\"" "-DSOLUM_ENGINE_SOURCE=\"$SOURCE\"" \
    -c "$HERE/src/{}" -o "$objects/{}.o"
}

build() {  # build FILE BUILD-NAME [flags...]
  file="$1.$EXT"; shift
  compile "$@" -fPIC
  "$CXX" -shared "$objects"/*.o $NAME"$file" -o "$PREFIX/lib/$file"
  rm -rf "$objects"
  echo "built $PREFIX/lib/$file ($name)"
}

# For the browser: one file with no JavaScript of Emscripten's beside it, for a page to load into
# its audio thread. WebAssembly's own exceptions and 128-bit SIMD: every browser since 2023.
build_wasm() {
  compile wasm -msimd128 -fwasm-exceptions
  # everything the header declares
  names="$(sed -n 's/^SOLUM_ENGINE_API.*[ *]\(solum_engine_[a-z_]*\)(.*/_\1/p' "$HERE/solum_engine.h" | paste -sd, -)"
  "$CXX" -O3 -fwasm-exceptions "$objects"/*.o --no-entry -sSTANDALONE_WASM -sALLOW_MEMORY_GROWTH \
    -sSTACK_SIZE=1MB "-sEXPORTED_FUNCTIONS=_malloc,_free,$names" -o "$PREFIX/lib/solum-engine.wasm"
  rm -rf "$objects"
  echo "built $PREFIX/lib/solum-engine.wasm"
}

if [ "${3:-}" = wasm ]; then
  CXX=em++
  build_wasm
  exit
fi

case "$(uname -m)" in
  x86_64)
    build libsolum-engine x86-64 -march=x86-64
    build libsolum-engine-v3 x86-64-v3 -march=x86-64-v3 ;;
  arm64 | aarch64) build libsolum-engine arm64 ;;
  *) build libsolum-engine "$(uname -m)" ;;
esac
