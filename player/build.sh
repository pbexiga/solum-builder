#!/bin/sh
# solum-player and solum-player-render, for this computer. `make player` runs it: in a container
# on Linux, straight on a Mac. What it fetches is pinned here, and nowhere else.
#   build.sh PREFIX WORKDIR    puts the programs in PREFIX, keeps everything else in WORKDIR
# Needs a C++20 compiler, CMake (on a Mac without one it gets its own into WORKDIR), curl and tar;
# on Linux also the libraries in Containerfile.
set -eu

JUCE_VERSION=9.0.7
JUCE_SHA256=3c05d36036cd218d4102183e202175a73560b97b083ae3b31a39e02ea012d4d9
NAM_VERSION=0.6.2
NAM_SHA256=c5431689c06970f4314d7457558b0de6a399a7a2ec373cd9c41a3a28517ed4af
CMAKE_VERSION=4.1.2

[ $# -eq 2 ] || { echo "usage: $0 PREFIX WORKDIR" >&2; exit 2; }
HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$1" "$2"
PREFIX="$(cd "$1" && pwd)"
WORK="$(cd "$2" && pwd)"

if command -v shasum >/dev/null; then sha() { shasum -a 256 "$@"; }; else sha() { sha256sum "$@"; }; fi
fetch() {  # fetch URL FOLDER SHA256: the release unpacked in $WORK/FOLDER, unless it's there
  [ ! -d "$WORK/$2" ] || return 0
  curl --fail --silent --show-error --location --output "$WORK/$2.tar.gz" "$1"
  [ "$(sha "$WORK/$2.tar.gz" | cut -d' ' -f1)" = "$3" ] || {
    echo "$2 isn't the file expected (checksum); nothing was built. Run it again." >&2
    exit 1
  }
  # beside it first: one that's interrupted isn't taken for whole the next time
  rm -rf "$WORK/unpacking"
  mkdir "$WORK/unpacking"
  tar -xzf "$WORK/$2.tar.gz" -C "$WORK/unpacking"
  mv "$WORK/unpacking/$2" "$WORK/$2"
}
fetch "https://github.com/juce-framework/JUCE/archive/refs/tags/$JUCE_VERSION.tar.gz" \
  "JUCE-$JUCE_VERSION" "$JUCE_SHA256"
fetch "https://github.com/sdatkinson/NeuralAmpModelerCore/archive/refs/tags/v$NAM_VERSION.tar.gz" \
  "NeuralAmpModelerCore-$NAM_VERSION" "$NAM_SHA256"

export MACOSX_DEPLOYMENT_TARGET=14.0  # the oldest macOS it runs on, as scripts/mac_app.sh; ignored on Linux

# solum-engine by its own recipe, which also brings the Eigen that NAM's core is built with
"$HERE/../engine/build.sh" "$WORK/engine" "$WORK/engine-work"
EIGEN="$(ls -d "$WORK"/engine-work/eigen-*/)"

# Built for the computer it runs on, so the faster engine is picked here, not when it starts
FLAGS=""
case "$(uname -s)-$(uname -m)" in
  Darwin-*) ENGINE=libsolum-engine.dylib ;;
  Linux-x86_64)
    if grep -qw avx2 /proc/cpuinfo && grep -qw fma /proc/cpuinfo; then
      ENGINE=libsolum-engine-v3.so
      FLAGS=-march=x86-64-v3
    else ENGINE=libsolum-engine.so; fi ;;
  *) ENGINE=libsolum-engine.so ;;
esac

CMAKE=cmake
if ! command -v cmake >/dev/null; then
  CMAKE="$WORK/cmake/bin/cmake"
  [ -x "$CMAKE" ] || {
    python3 -m venv "$WORK/cmake"
    "$WORK/cmake/bin/pip" install --quiet "cmake==$CMAKE_VERSION"
  }
fi
MADE="$WORK/build"
"$CMAKE" -S "$HERE" -B "$MADE" -DCMAKE_BUILD_TYPE=Release \
  "-DCMAKE_OSX_DEPLOYMENT_TARGET=$MACOSX_DEPLOYMENT_TARGET" \
  "-DJUCE_DIR=$WORK/JUCE-$JUCE_VERSION" "-DNAM_DIR=$WORK/NeuralAmpModelerCore-$NAM_VERSION" \
  "-DEIGEN_DIR=$EIGEN" "-DENGINE_LIB=$WORK/engine/lib/$ENGINE" "-DPLAYER_FLAGS=$FLAGS"
"$CMAKE" --build "$MADE" --parallel "$(nproc 2>/dev/null || sysctl -n hw.ncpu)"

cp "$WORK/engine/lib/$ENGINE" "$PREFIX/"
cp "$MADE/solum-player-render_artefacts/Release/solum-player-render" "$PREFIX/"
cp "$MADE/solum-player-look_artefacts/Release/solum-player-look" "$PREFIX/"
if [ "$(uname -s)" = Darwin ]; then
  APP="$PREFIX/solum-player.app"
  mkdir -p "$APP"
  cp -R "$MADE/solum-player_artefacts/Release/solum-player.app/." "$APP"
  mkdir -p "$APP/Contents/Frameworks"
  cp "$WORK/engine/lib/$ENGINE" "$APP/Contents/Frameworks/"
  codesign --force --deep --sign - "$APP"  # so macOS remembers it may use the input
  echo "built $APP"
else
  cp "$MADE/solum-player_artefacts/Release/solum-player" "$PREFIX/"
  echo "built $PREFIX/solum-player"
fi
