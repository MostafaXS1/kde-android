#!/usr/bin/env bash
# Download and install Eigen 3.4.0 (header-only C++ linear algebra library).
# Used by KStars (Eigen3::Eigen) and shared with future Qt/KF6 adapters.
set -Eeuo pipefail

PREFIX="${1:?Usage: build_eigen3.sh <install-prefix> [work-dir]}"
WORK="${2:-/tmp/kdenlive-eigen3-build}"
VERSION="${EIGEN_VERSION:-3.4.0}"
URL="https://gitlab.com/libeigen/eigen/-/archive/${VERSION}/eigen-${VERSION}.tar.bz2"
SHA256="b4c198460eba6f28d34894e3a5710998818515104d6e74e5cc331ce31e46e626"
STAMP="$PREFIX/.stamp-eigen-${VERSION}"

if [[ -f "$STAMP" && -f "$PREFIX/share/eigen3/cmake/Eigen3Config.cmake" ]]; then
    echo "Eigen ${VERSION} already installed in $PREFIX"
    exit 0
fi

mkdir -p "$PREFIX" "$WORK"
TAR="$WORK/eigen-${VERSION}.tar.bz2"
if [[ ! -f "$TAR" ]] || ! printf '%s  %s\n' "$SHA256" "$TAR" | sha256sum -c - >/dev/null 2>&1; then
    rm -f "$TAR"
    curl -fSL --retry 3 --retry-delay 5 "$URL" -o "$TAR"
fi
printf '%s  %s\n' "$SHA256" "$TAR" | sha256sum -c -

rm -rf "$WORK/src" "$WORK/build"
mkdir -p "$WORK/src"
tar -xjf "$TAR" -C "$WORK/src" --strip-components=1

cmake -G Ninja -S "$WORK/src" -B "$WORK/build" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$PREFIX" \
    -DCMAKE_INSTALL_DATADIR=share \
    -DCMAKE_INSTALL_LIBDIR=lib \
    -DBUILD_TESTING=OFF \
    -DEIGEN_TEST_NOQT=ON \
    -DEIGEN_BUILD_DOC=OFF \
    -DEIGEN_BUILD_PKGCONFIG=OFF
cmake --install "$WORK/build"

if [[ ! -f "$PREFIX/share/eigen3/cmake/Eigen3Config.cmake" ]]; then
    FOUND_CFG="$(find "$PREFIX" -maxdepth 6 -name 'Eigen3Config.cmake' 2>/dev/null | head -n 1 || true)"
    if [[ -n "$FOUND_CFG" && -f "$FOUND_CFG" ]]; then
        mkdir -p "$PREFIX/share/eigen3/cmake"
        cp -f "$(dirname "$FOUND_CFG")"/*.cmake "$PREFIX/share/eigen3/cmake/"
    else
        echo "ERROR: Eigen3Config.cmake missing under $PREFIX" >&2
        exit 1
    fi
fi

touch "$STAMP"
echo "Installed Eigen ${VERSION} into $PREFIX"
