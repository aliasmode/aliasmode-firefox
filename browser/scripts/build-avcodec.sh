#!/bin/bash
#
# Build the library with the decoders of AAC, H.264 and HEVC that the Linux
# package has beside libxul (patches/linux-own-avcodec.patch), from the FFmpeg
# release that Firefox has a part of in media/ffvpx. Needs `make mozbootstrap`:
# the clang and the sysroot are those of the browser, so the library runs on
# every system that the browser runs on.
#
#   bash scripts/build-avcodec.sh <x86_64|arm64|i686> <folder>
#
set -euo pipefail

VERSION=9.0.1
SHA256=cf38e0e28c7e5605942c4a77755349b0145804a397af37eb1fb4c77cb237f635

case $1 in
  x86_64) triple=x86_64-linux-gnu ;;
  arm64) triple=aarch64-linux-gnu ;;
  i686) triple=i686-linux-gnu ;;
esac
mkdir -p "$2"
out=$(realpath "$2")/libaliasmode-avcodec.so
moz=${MOZBUILD_STATE_PATH:-$HOME/.mozbuild}
export PATH=$moz/clang/bin:$moz/nasm:$PATH
cc="clang --target=$triple --sysroot=$moz/sysroot-$triple -fuse-ld=lld"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
curl -sSfL --retry 4 -o ffmpeg.tar.xz "https://ffmpeg.org/releases/ffmpeg-$VERSION.tar.xz"
echo "$SHA256  ffmpeg.tar.xz" | sha256sum -c -
tar -xf ffmpeg.tar.xz --strip-components=1

./configure --enable-cross-compile --target-os=linux --arch="${triple%%-*}" \
  --cc="$cc" --ar=llvm-ar --nm=llvm-nm --ranlib=llvm-ranlib --strip=llvm-strip \
  --disable-everything --enable-decoder=aac,h264,hevc \
  --disable-autodetect --disable-debug --disable-doc --disable-network --disable-programs \
  --disable-avdevice --disable-avfilter --disable-avformat --disable-swresample --disable-swscale \
  --enable-pic --enable-pthreads
make -j"$(nproc)" libavcodec/libavcodec.a libavutil/libavutil.a

# One file: Firefox takes the functions of libavutil from the same handle.
echo '{ global: av_*; avcodec_*; avutil_*; local: *; };' > exports.map
$cc -shared -o "$out" -Wl,-soname,"$(basename "$out")" \
  -Wl,--whole-archive libavcodec/libavcodec.a libavutil/libavutil.a -Wl,--no-whole-archive \
  -Wl,-Bsymbolic -Wl,--version-script=exports.map -Wl,--gc-sections \
  -Wl,-z,defs -Wl,-z,relro -Wl,-z,now -Wl,-z,noexecstack -lm -lpthread
llvm-strip "$out"
ls -l "$out"
