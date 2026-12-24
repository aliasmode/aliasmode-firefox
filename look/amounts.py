# The amounts of a profile, as dom/canvas/WebGLShader.cpp takes them from aliasmode:canvasSeed.
import sys
M = (1 << 64) - 1
def mix(x):
    # mozilla::gfx::profile_raster::Mix
    x ^= x >> 30; x = x * 0xbf58476d1ce4e5b9 & M
    x ^= x >> 27; x = x * 0x94d049bb133111eb & M
    return x ^ x >> 31
def amounts(seed):
    d = mix(seed ^ 0x7765626c67656f); out = []
    for i in range(4):
        d = mix(d + 0x9e3779b97f4a7c15 & M)
        size = (2 + (12 if i < 2 else 7) * ((d & 0xffffff) / 0x1000000)) / 256
        out.append(-size if d >> 63 else size)
    return out
if __name__ == '__main__':
    print(','.join(f'{v:.9g}' for v in amounts(int(sys.argv[1]))))
