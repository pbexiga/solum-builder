#!/bin/bash
# `make mac-app` (D-326): build the Mac app from this checkout, bringing everything it and
# its tests need into build/mac/ (git-ignored). Needs only an Apple Silicon Mac with
# Xcode's command-line tools. Writes dist/Solum-Builder-<version>.dmg.
#   SKIP_TESTS=1   leave the test suites out (the app's own smoke test still runs)
#   MAC_SIGN_IDENTITY, NOTARY_KEY_FILE, NOTARY_KEY_ID, NOTARY_ISSUER_ID
#                  sign with a Developer ID and notarise (scripts/mac_sign.sh, D-330);
#                  without them the app is signed by us, ad hoc (D-326)
# How it works and how to update what it pins: docs/maintain/mac-app.md
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
BUILD="$REPO/build/mac"
DIST="$REPO/dist"
TOOLS="$BUILD/tools"
cd "$REPO"

# What the build pins. A changed download fails its checksum and stops the build.
PYTHON_VERSION=3.12
UV_VERSION=0.11.8
UV_SHA256=c729adb365114e844dd7f9316313a7ed6443b89bb5681d409eebac78b0bd06c8
MAMBA_VERSION=2.10.0-0
MAMBA_SHA256=ac64879196cd2dac613001da3ca6692d50a2ae1610abea22de054de24dae6476
export MACOSX_DEPLOYMENT_TARGET=14.0
# ngspice's version, checksum, flags and options are scripts/ngspice_build.sh's (D-327),
# shared with the Docker image. Apple clang 21 refuses a header of the HICUM model without this.
export NG_EXTRA_CXXFLAGS="-Wno-invalid-specialization"

say() { printf '\n== %s\n' "$*"; }
fail() { printf '\nmake mac-app: %s\n' "$*" >&2; exit 1; }

fetch() {  # fetch URL FILE SHA256
  [ -f "$2" ] || curl --fail --silent --show-error --location --output "$2" "$1"
  echo "$3  $2" | shasum -a 256 --check --status || {
    rm -f "$2"
    fail "$(basename "$2") isn't the file expected (checksum). Nothing was used; run it again, and if it repeats, see docs/maintain/mac-app.md."
  }
}

[ "$(uname -s)" = Darwin ] && [ "$(uname -m)" = arm64 ] || fail "the Mac app is built on an Apple Silicon Mac."
xcode-select -p >/dev/null 2>&1 || fail "Xcode's command-line tools are missing. Install them with: xcode-select --install"
mkdir -p "$TOOLS" "$DIST"

say "Tools (uv $UV_VERSION, micromamba $MAMBA_VERSION)"
if [ ! -x "$TOOLS/uv" ]; then
  fetch "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-aarch64-apple-darwin.tar.gz" "$TOOLS/uv.tar.gz" "$UV_SHA256"
  tar -xzf "$TOOLS/uv.tar.gz" -C "$TOOLS" --strip-components 1 uv-aarch64-apple-darwin/uv
fi
if [ ! -x "$TOOLS/micromamba" ]; then
  fetch "https://github.com/mamba-org/micromamba-releases/releases/download/$MAMBA_VERSION/micromamba-osx-arm64" "$TOOLS/micromamba.download" "$MAMBA_SHA256"
  cp "$TOOLS/micromamba.download" "$TOOLS/micromamba" && chmod +x "$TOOLS/micromamba"
fi
# everything uv and micromamba keep stays in the build folder
export UV_PYTHON_INSTALL_DIR="$BUILD/uv-python" UV_CACHE_DIR="$BUILD/uv-cache" UV_PYTHON_PREFERENCE=only-managed
export MAMBA_ROOT_PREFIX="$BUILD/mamba-root"

say "Python $PYTHON_VERSION and the packages"
[ -x "$BUILD/venv/bin/python" ] || "$TOOLS/uv" venv --quiet --python "$PYTHON_VERSION" "$BUILD/venv"
"$TOOLS/uv" pip install --quiet --python "$BUILD/venv/bin/python" -c requirements.txt -e '.[dev,mac]'
PY="$BUILD/venv/bin/python"

NG="$BUILD/ngspice"
NG_STAMP="$(shasum -a 256 scripts/ngspice_build.sh | cut -d' ' -f1)|$MACOSX_DEPLOYMENT_TARGET|$NG_EXTRA_CXXFLAGS"
if [ "$(cat "$NG/.built" 2>/dev/null)" != "$NG_STAMP" ]; then
  say "ngspice: the library and the program (about 6 minutes, once)"
  rm -rf "$NG"
  scripts/ngspice_build.sh "$NG" "$BUILD/ngspice-work" || fail "ngspice didn't build (above)."
  echo "$NG_STAMP" >"$NG/.built"
fi

say "solum-engine, the live engine"
ENGINE="$BUILD/solum-engine"
engine/build.sh "$ENGINE" "$BUILD/solum-engine-work" || fail "solum-engine didn't build (above)."

LIBS="$BUILD/pdflibs"
LOCK="$REPO/packaging/mac/pdflibs.lock"
if ! cmp -s "$LOCK" "$LIBS/.lock" 2>/dev/null; then
  say "The PDF libraries (Pango, HarfBuzz, fontconfig) from conda-forge"
  rm -rf "$LIBS"
  "$TOOLS/micromamba" create --yes --quiet --prefix "$LIBS" --file "$LOCK" >/dev/null
  cp "$LOCK" "$LIBS/.lock"
fi

# The libraries are found by this variable (ctypes.util.find_library reads it). macOS
# strips DYLD_* from the environment of its own programs (make, sh, env), so it is set
# here, on the lines that start our Python, and nowhere earlier.
FOUND="$NG/lib:$LIBS/lib"
export SOLUM_ENGINE_DIR="$ENGINE/lib"

if [ -z "${SKIP_TESTS:-}" ]; then
  ulimit -n 4096 || true  # macOS gives a shell 256 open files: too few for a worker's tests
  # not the layout tests: plain Python, the same on any machine and checked on Linux before
  # every merge (make layout), and 25-40 min on GitHub's 3-core Mac (D-475)
  say "Tests against this ngspice: unit, simulation, rules, acceptance (not layout)"
  PATH="$BUILD/venv/bin:$NG/bin:$PATH" DYLD_FALLBACK_LIBRARY_PATH="$FOUND" \
    "$PY" -m pytest -q -n auto -m "not timing" tests/unit tests/sim tests/rules
  PATH="$BUILD/venv/bin:$NG/bin:$PATH" DYLD_FALLBACK_LIBRARY_PATH="$FOUND" \
    "$PY" -m pytest -q -n 4 --dist loadfile -m "not timing and not layout" tests/acceptance
fi

say "The app"
rm -rf "$BUILD/SolumBuilder.iconset"
DYLD_FALLBACK_LIBRARY_PATH="$FOUND" "$PY" scripts/mac_icon.py "$BUILD/SolumBuilder.iconset"
iconutil --convert icns --output "$BUILD/SolumBuilder.icns" "$BUILD/SolumBuilder.iconset"
rm -rf "$DIST/Solum Builder.app" "$DIST/Solum Builder"
SOLUM_MAC_BUILD="$BUILD" DYLD_FALLBACK_LIBRARY_PATH="$FOUND" "$PY" -m PyInstaller --noconfirm \
  --distpath "$DIST" --workpath "$BUILD/pyinstaller" packaging/mac/solum.spec >"$BUILD/pyinstaller.log" 2>&1 \
  || fail "PyInstaller failed; see $BUILD/pyinstaller.log"
rm -rf "$DIST/Solum Builder"  # PyInstaller's folder form; the .app is what ships
APP="$DIST/Solum Builder.app"
if [ -n "${MAC_SIGN_IDENTITY:-}" ]; then
  say "Signing ($MAC_SIGN_IDENTITY)"
  scripts/mac_sign.sh app "$APP"
else
  codesign --verify --deep "$APP" || fail "the app's (ad-hoc) signature doesn't verify."
fi

say "Smoke test of the built app"
"$PY" scripts/mac_smoke.py "$APP" "$BUILD"
NOTARISE="${NOTARY_KEY_FILE:-}"
if [ -n "$NOTARISE" ]; then
  say "Notarising the app"
  scripts/mac_sign.sh notarise "$APP"
fi

VERSION="$("$PY" -c 'import solum; print(solum.__version__)')"
DMG="$DIST/Solum-Builder-$VERSION.dmg"
say "The disk image"
STAGE="$BUILD/dmg"
rm -rf "$STAGE" "$DMG" && mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/" && ln -s /Applications "$STAGE/Applications"
hdiutil create -quiet -volname "Solum Builder" -srcfolder "$STAGE" -format UDZO "$DMG"
rm -rf "$STAGE"
BY="signed by us (ad hoc), not by Apple"
if [ -n "${MAC_SIGN_IDENTITY:-}" ]; then
  scripts/mac_sign.sh dmg "$DMG"
  BY="signed by $MAC_SIGN_IDENTITY, not notarised"
fi
if [ -n "$NOTARISE" ]; then
  say "Notarising the disk image"
  scripts/mac_sign.sh notarise "$DMG"
  BY="signed by $MAC_SIGN_IDENTITY and notarised by Apple"
fi
printf '\nBuilt %s (%s), %s.\n' "$DMG" "$(du -h "$DMG" | cut -f1)" "$BY"
