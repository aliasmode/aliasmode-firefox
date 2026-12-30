#!/bin/bash
#
# Build the library with the decoders of AAC, H.264 and HEVC and the encoder of
# H.264 that the Linux package has beside libxul
# (patches/linux-own-avcodec.patch), from the FFmpeg release that Firefox has a
# part of in media/ffvpx and from Cisco's OpenH264. Needs `make mozbootstrap`:
# the clang and the sysroot are those of the browser, so the library runs on
# every system that the browser runs on.
#
#   bash scripts/build-avcodec.sh <x86_64|arm64|i686> <folder>
#
set -euo pipefail

VERSION=9.0.1
SHA256=cf38e0e28c7e5605942c4a77755349b0145804a397af37eb1fb4c77cb237f635
OPENH264=2.7.0
OPENH264_SHA256=5178775c8b440073e70920e97d195efff721c0e56d0a78cc82c919e95d54924d

case $1 in
  x86_64) triple=x86_64-linux-gnu ;;
  arm64) triple=aarch64-linux-gnu ;;
  i686) triple=i686-linux-gnu ;;
esac
mkdir -p "$2"
out=$(realpath "$2")/libaliasmode-avcodec.so
moz=${MOZBUILD_STATE_PATH:-$HOME/.mozbuild}
export PATH=$moz/clang/bin:$moz/nasm:$PATH
target="--target=$triple --sysroot=$moz/sysroot-$triple -fuse-ld=lld"
cc="clang $target"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
curl -sSfL --retry 4 -o ffmpeg.tar.xz "https://ffmpeg.org/releases/ffmpeg-$VERSION.tar.xz"
curl -sSfL --retry 4 -o openh264.tar.gz "https://github.com/cisco/openh264/archive/refs/tags/v$OPENH264.tar.gz"
printf '%s  %s\n' "$SHA256" ffmpeg.tar.xz "$OPENH264_SHA256" openh264.tar.gz | sha256sum -c -
tar -xf ffmpeg.tar.xz --strip-components=1
mkdir openh264
tar -xf openh264.tar.gz --strip-components=1 -C openh264

make -C openh264 -j"$(nproc)" OS=linux ARCH="${triple%%-*}" ENABLEPIC=Yes \
  CC="$cc" CXX="clang++ $target" AR=llvm-ar libopenh264.a
cat > openh264.pc <<EOF
Name: openh264
Description: OpenH264
Version: $OPENH264
Cflags: -I$work/openh264/codec/api
Libs: -L$work/openh264 -lopenh264 -lstdc++ -lm -lpthread
EOF

PKG_CONFIG_PATH=$work ./configure --enable-cross-compile --target-os=linux --arch="${triple%%-*}" \
  --cc="$cc" --ar=llvm-ar --nm=llvm-nm --ranlib=llvm-ranlib --strip=llvm-strip \
  --disable-everything --enable-decoder=aac,h264,hevc \
  --enable-libopenh264 --enable-encoder=libopenh264 \
  --disable-autodetect --disable-debug --disable-doc --disable-network --disable-programs \
  --disable-avdevice --disable-avfilter --disable-avformat --disable-swresample --disable-swscale \
  --enable-pic --enable-pthreads
make -j"$(nproc)" libavcodec/libavcodec.a libavutil/libavutil.a

# One file: Firefox takes the functions of libavutil from the same handle.
echo '{ global: av_*; avcodec_*; avutil_*; local: *; };' > exports.map
$cc -shared -o "$out" -Wl,-soname,"$(basename "$out")" \
  -Wl,--whole-archive libavcodec/libavcodec.a libavutil/libavutil.a -Wl,--no-whole-archive \
  openh264/libopenh264.a -lstdc++ \
  -Wl,-Bsymbolic -Wl,--version-script=exports.map -Wl,--gc-sections \
  -Wl,-z,defs -Wl,-z,relro -Wl,-z,now -Wl,-z,noexecstack -lm -lpthread
llvm-strip "$out"
ls -l "$out"
