# test.sh <folder with libEGL.dylib, libGLESv2.dylib and include>
set -u; L=$(cd $1 && pwd); D=$(cd $(dirname $0) && pwd)
if [ "$(uname)" = Darwin ]; then X=dylib; API=metal; W=; else X=so; API=gl; W="xvfb-run -a"; fi
clang++ -std=c++20 -O1 -I $L/include $D/place.cpp -o place $L/libEGL.$X $L/libGLESv2.$X -Wl,-rpath,$L || exit 1
run() { n=$1; shift; echo "== $n"; env DYLD_LIBRARY_PATH=$L TEXT=$n.txt "$@" $W ./place $API 2>&1 | sed "s/^ROW /ROW $n | /"; }
run off
amounts() { echo APOSTATE_WEBGL_MOVE_X=$1 APOSTATE_WEBGL_MOVE_Y=$2 APOSTATE_WEBGL_MORE_X=$3 APOSTATE_WEBGL_MORE_Y=$4; }
run one $(amounts 1920 -1440 1200 -900)
run two $(amounts -960 2400 -700 1500)
run max $(amounts 3584 3584 2304 2304)
run min $(amounts -3584 -3584 -2304 -2304)
run notweb $(amounts 3584 3584 2304 2304) NOT_WEBGL=1
cmp off.txt one.txt && echo "ROW text same"; echo ---- text; grep -n "gl_Position\|XFB\|struct ANGLEUniformBlock\|unused\|baseInstance\|acbBuffer" off.txt | head -40
