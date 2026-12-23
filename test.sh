# test.sh <folder with libEGL.dylib, libGLESv2.dylib and include>
set -u; L=$(cd $1 && pwd); D=$(cd $(dirname $0) && pwd)
if [ "$(uname)" = Darwin ]; then X=dylib; API=metal; W=; else X=so; API=gl; W="xvfb-run -a"; fi
clang++ -std=c++20 -O1 -I $L/include $D/place.cpp -o place $L/libEGL.$X $L/libGLESv2.$X -Wl,-rpath,$L || exit 1
run() { n=$1; shift; echo "== $n"; env DYLD_LIBRARY_PATH=$L TEXT=$n.txt "$@" $W ./place $API 2>&1 | sed "s/^ROW /ROW $n | /"; }
run off
run one APOSTATE_WEBGL_MOVE_X=120 APOSTATE_WEBGL_MOVE_Y=-90 APOSTATE_WEBGL_LEAN_X=40 APOSTATE_WEBGL_LEAN_Y=-55
run two APOSTATE_WEBGL_MOVE_X=-60 APOSTATE_WEBGL_MOVE_Y=150 APOSTATE_WEBGL_LEAN_X=-20 APOSTATE_WEBGL_LEAN_Y=33
run max APOSTATE_WEBGL_MOVE_X=160 APOSTATE_WEBGL_MOVE_Y=160 APOSTATE_WEBGL_LEAN_X=64 APOSTATE_WEBGL_LEAN_Y=64
run min APOSTATE_WEBGL_MOVE_X=-160 APOSTATE_WEBGL_MOVE_Y=-160 APOSTATE_WEBGL_LEAN_X=-64 APOSTATE_WEBGL_LEAN_Y=-64
run notweb APOSTATE_WEBGL_MOVE_X=160 APOSTATE_WEBGL_MOVE_Y=160 APOSTATE_WEBGL_LEAN_X=64 APOSTATE_WEBGL_LEAN_Y=64 NOT_WEBGL=1
cmp off.txt one.txt && echo "ROW text same"; echo ---- text; grep -n "gl_Position\|XFB\|struct ANGLEUniformBlock\|unused\|baseInstance\|acbBuffer" off.txt | head -40
