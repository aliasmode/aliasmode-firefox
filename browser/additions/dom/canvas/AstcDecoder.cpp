/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

// ASTC for a card that has none. Every Apple chip decodes this format, and most
// cards of other computers do not, so a macOS identity needs it in software
// there. Follows the chapter "ASTC Compressed Texture Image Formats" of the
// Khronos Data Format Specification 1.3; the names in the comments are the
// ones used there.

#include "AstcDecoder.h"

#include <algorithm>
#include <array>
#include <cstring>
#include <utility>

namespace mozilla::webgl {
namespace {

constexpr uint32_t kMaxBlockSide = 12;
constexpr uint32_t kMaxWeights = 64;
constexpr uint32_t kMaxColorValues = 18;
constexpr uint32_t kMaxPartitions = 4;

// -- Integer sequences: values of 2 to 256 steps in a fraction of a bit --

// A value is `digit << bits | low bits`, and `digit` has `base` steps.
struct ValueRange {
  uint32_t bits;
  uint32_t base;
};

// 2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 24, 32, 40, 48, 64, 80, 96, 128, 160, 192
// and 256 steps. Weights use the first 12, colors the ones from 6 steps on.
constexpr std::array<ValueRange, 21> kRanges = {
    {{1, 1}, {0, 3}, {2, 1}, {0, 5}, {1, 3}, {3, 1}, {1, 5},
     {2, 3}, {4, 1}, {2, 5}, {3, 3}, {5, 1}, {3, 5}, {4, 3},
     {6, 1}, {4, 5}, {5, 3}, {7, 1}, {5, 5}, {6, 3}, {8, 1}}};
constexpr size_t kWeightRanges = 12;
constexpr size_t kFirstColorRange = 4;

constexpr uint32_t SequenceBits(uint32_t count, const ValueRange& range) {
  uint32_t bits = count * range.bits;
  if (range.base == 3) bits += (count * 8 + 4) / 5;
  if (range.base == 5) bits += (count * 7 + 2) / 3;
  return bits;
}

constexpr uint32_t Bit(uint32_t value, uint32_t index) {
  return (value >> index) & 1;
}

// Five values of three steps in eight bits.
constexpr std::array<uint8_t, 5> Trits(uint32_t t) {
  std::array<uint8_t, 5> out = {};
  uint32_t c = 0;
  if (((t >> 2) & 7) == 7) {
    c = (t >> 5) << 2 | (t & 3);
    out[4] = out[3] = 2;
  } else {
    c = t & 31;
    const bool isTwo = ((t >> 5) & 3) == 3;
    out[4] = isTwo ? 2 : t >> 7;
    out[3] = isTwo ? t >> 7 : (t >> 5) & 3;
  }
  if ((c & 3) == 3) {
    out[2] = 2;
    out[1] = c >> 4;
    out[0] = Bit(c, 3) << 1 | (Bit(c, 2) & ~Bit(c, 3));
  } else if (((c >> 2) & 3) == 3) {
    out[2] = out[1] = 2;
    out[0] = c & 3;
  } else {
    out[2] = c >> 4;
    out[1] = (c >> 2) & 3;
    out[0] = Bit(c, 1) << 1 | (Bit(c, 0) & ~Bit(c, 1));
  }
  return out;
}

// Three values of five steps in seven bits.
constexpr std::array<uint8_t, 5> Quints(uint32_t q) {
  std::array<uint8_t, 5> out = {};
  if (((q >> 1) & 3) == 3 && (q >> 5) == 0) {
    const uint32_t free = ~Bit(q, 0);
    out[2] = Bit(q, 0) << 2 | (Bit(q, 4) & free) << 1 | (Bit(q, 3) & free);
    out[1] = out[0] = 4;
    return out;
  }
  uint32_t c = 0;
  if (((q >> 1) & 3) == 3) {
    out[2] = 4;
    c = ((q >> 3) & 3) << 3 | (~(q >> 5) & 3) << 1 | Bit(q, 0);
  } else {
    out[2] = q >> 5;
    c = q & 31;
  }
  if ((c & 7) == 5) {
    out[1] = 4;
    out[0] = c >> 3;
  } else {
    out[1] = c >> 3;
    out[0] = c & 7;
  }
  return out;
}

// Repeats the `bits` low bits of a value until they fill `width` bits.
constexpr uint32_t Repeat(uint32_t value, uint32_t bits, uint32_t width) {
  uint32_t out = value << (width - bits);
  for (uint32_t have = bits; have < width; have *= 2) out |= out >> have;
  return out;
}

// 0 to 255 for a color value of the sequence.
constexpr uint8_t UnquantizeColor(const ValueRange& range, uint32_t value) {
  if (range.base == 1) return Repeat(value, range.bits, 8);
  const uint32_t digit = value >> range.bits;
  const uint32_t a = (value & 1) ? 0x1FF : 0;
  const uint32_t x = (value & ((1 << range.bits) - 1)) >> 1;
  uint32_t b = 0, c = 0;
  if (range.base == 3) {
    constexpr std::array<uint8_t, 7> kC = {0, 204, 93, 44, 22, 11, 5};
    const std::array<uint32_t, 7> kB = {
        0, 0, x * 0x116, x * 0x85, x * 0x41, x << 5 | x >> 2, x << 4 | x >> 4};
    b = kB[range.bits];
    c = kC[range.bits];
  } else {
    constexpr std::array<uint8_t, 6> kC = {0, 113, 54, 26, 13, 6};
    const std::array<uint32_t, 6> kB = {0,
                                        0,
                                        x * 0x10C,
                                        x << 7 | x << 1 | x >> 1,
                                        x << 6 | x >> 1,
                                        x << 5 | x >> 3};
    b = kB[range.bits];
    c = kC[range.bits];
  }
  return (a & 0x80) | ((digit * c + b) ^ a) >> 2;
}

// 0 to 64 for a weight of the sequence.
constexpr uint8_t UnquantizeWeight(const ValueRange& range, uint32_t value) {
  uint32_t out = 0;
  if (range.base == 1) {
    out = Repeat(value, range.bits, 6);
  } else if (!range.bits) {
    constexpr std::array<uint8_t, 3> kThree = {0, 32, 63};
    constexpr std::array<uint8_t, 5> kFive = {0, 16, 32, 47, 63};
    out = range.base == 3 ? kThree[value] : kFive[value];
  } else {
    const uint32_t digit = value >> range.bits;
    const uint32_t a = (value & 1) ? 0x7F : 0;
    const uint32_t x = (value & ((1 << range.bits) - 1)) >> 1;
    uint32_t b = 0, c = 0;
    if (range.base == 3) {
      constexpr std::array<uint8_t, 4> kC = {0, 50, 23, 11};
      b = range.bits == 3 ? x * 0x21 : x * 0x45;
      c = kC[range.bits];
    } else {
      constexpr std::array<uint8_t, 3> kC = {0, 28, 13};
      b = x * 0x42;
      c = kC[range.bits];
    }
    out = (a & 0x20) | ((digit * c + b) ^ a) >> 2;
  }
  return out > 32 ? out + 1 : out;
}

struct Tables {
  std::array<std::array<uint8_t, 5>, 256> trits = {};
  std::array<std::array<uint8_t, 5>, 128> quints = {};
  std::array<std::array<uint8_t, 256>, kRanges.size()> color = {};
  std::array<std::array<uint8_t, 32>, kWeightRanges> weight = {};

  constexpr Tables() {
    for (uint32_t i = 0; i < trits.size(); i++) trits[i] = Trits(i);
    for (uint32_t i = 0; i < quints.size(); i++) quints[i] = Quints(i);
    for (size_t r = 0; r < kRanges.size(); r++) {
      const uint32_t steps = kRanges[r].base << kRanges[r].bits;
      for (uint32_t v = 0; v < steps; v++) {
        if (r >= kFirstColorRange) color[r][v] = UnquantizeColor(kRanges[r], v);
        if (r < kWeightRanges) weight[r][v] = UnquantizeWeight(kRanges[r], v);
      }
    }
  }
};

constexpr Tables kTables;

// The 128 bits of a block.
class Bits {
 public:
  explicit Bits(const uint8_t* block) {
    for (uint32_t i = 0; i < 8; i++) {
      mLow |= uint64_t(block[i]) << (8 * i);
      mHigh |= uint64_t(block[8 + i]) << (8 * i);
    }
  }

  // `count` bits, at most 16, from bit `first` on.
  uint32_t Read(uint32_t first, uint32_t count) const {
    uint64_t bits;
    if (first >= 64) {
      bits = first >= 128 ? 0 : mHigh >> (first - 64);
    } else {
      bits = mLow >> first;
      if (first) bits |= mHigh << (64 - first);
    }
    return uint32_t(bits) & ((1u << count) - 1);
  }

  // The same bits, the last one first.
  Bits Reversed() const { return Bits(Reverse(mHigh), Reverse(mLow)); }

 private:
  Bits(uint64_t low, uint64_t high) : mLow(low), mHigh(high) {}

  static uint64_t Reverse(uint64_t v) {
    v = (v >> 1 & 0x5555555555555555) | (v & 0x5555555555555555) << 1;
    v = (v >> 2 & 0x3333333333333333) | (v & 0x3333333333333333) << 2;
    v = (v >> 4 & 0x0F0F0F0F0F0F0F0F) | (v & 0x0F0F0F0F0F0F0F0F) << 4;
    v = (v >> 8 & 0x00FF00FF00FF00FF) | (v & 0x00FF00FF00FF00FF) << 8;
    v = (v >> 16 & 0x0000FFFF0000FFFF) | (v & 0x0000FFFF0000FFFF) << 16;
    return v >> 32 | v << 32;
  }

  uint64_t mLow = 0;
  uint64_t mHigh = 0;
};

void ReadSequence(const Bits& bits, uint32_t pos, uint32_t count,
                  const ValueRange& range, uint8_t* out) {
  if (range.base == 1) {
    for (uint32_t i = 0; i < count; i++, pos += range.bits) {
      out[i] = bits.Read(pos, range.bits);
    }
    return;
  }
  // The digits of a group are packed, and the packed bits lie between the low
  // bits of its values.
  constexpr std::array<uint8_t, 5> kTritParts = {2, 2, 1, 2, 1};
  constexpr std::array<uint8_t, 5> kQuintParts = {3, 2, 2, 0, 0};
  const bool isTrits = range.base == 3;
  const uint32_t group = isTrits ? 5 : 3;
  const auto& parts = isTrits ? kTritParts : kQuintParts;
  for (uint32_t start = 0; start < count; start += group) {
    const uint32_t size = std::min(group, count - start);
    uint32_t packed = 0;
    uint32_t packedBits = 0;
    for (uint32_t i = 0; i < size; i++) {
      out[start + i] = bits.Read(pos, range.bits);
      pos += range.bits;
      packed |= bits.Read(pos, parts[i]) << packedBits;
      pos += parts[i];
      packedBits += parts[i];
    }
    const auto& digits =
        isTrits ? kTables.trits[packed] : kTables.quints[packed];
    for (uint32_t i = 0; i < size; i++) {
      out[start + i] |= digits[i] << range.bits;
    }
  }
}

// -- Block mode: the grid of weights --

struct Grid {
  uint32_t width;
  uint32_t height;
  uint32_t planes;
  uint32_t range;  // Index in kRanges.
  uint32_t bits;
};

// False for a reserved mode and for a grid that does not fit in the block.
bool ReadGrid(uint32_t mode, uint32_t blockWidth, uint32_t blockHeight,
              Grid* out) {
  const uint32_t a = (mode >> 5) & 3;
  const uint32_t b = (mode >> 7) & 3;
  uint32_t range = Bit(mode, 4);
  bool isDual = Bit(mode, 10);
  bool isHigh = Bit(mode, 9);
  uint32_t width, height;
  if (mode & 3) {
    range |= (mode & 3) << 1;
    switch ((mode >> 2) & 3) {
      case 0:
        width = b + 4;
        height = a + 2;
        break;
      case 1:
        width = b + 8;
        height = a + 2;
        break;
      case 2:
        width = a + 2;
        height = b + 8;
        break;
      default:
        width = (b & 2) ? (b & 1) + 2 : a + 2;
        height = (b & 2) ? a + 2 : (b & 1) + 6;
        break;
    }
  } else {
    if (!(mode & 12)) return false;
    range |= ((mode >> 2) & 3) << 1;
    switch (b) {
      case 0:
        width = 12;
        height = a + 2;
        break;
      case 1:
        width = a + 2;
        height = 12;
        break;
      case 2:
        width = a + 6;
        height = ((mode >> 9) & 3) + 6;
        isDual = isHigh = false;
        break;
      default:
        if (a > 1) return false;
        width = a ? 10 : 6;
        height = a ? 6 : 10;
        break;
    }
  }
  out->width = width;
  out->height = height;
  out->planes = isDual ? 2 : 1;
  out->range = range - 2 + (isHigh ? 6 : 0);
  const uint32_t weights = width * height * out->planes;
  out->bits = SequenceBits(weights, kRanges[out->range]);
  return width <= blockWidth && height <= blockHeight &&
         weights <= kMaxWeights && out->bits >= 24 && out->bits <= 96;
}

// -- Colors --

// Twelve bits for a high range channel, eight for the others.
struct Endpoints {
  std::array<std::array<int32_t, 4>, 2> color;
  bool isRgbHigh = false;
  bool isAlphaHigh = false;
};

constexpr int32_t kHighOne = 0x780;

void SetGray(std::array<int32_t, 4>& color, int32_t gray, int32_t alpha) {
  color = {gray, gray, gray, alpha};
}

std::array<int32_t, 4> BlueContract(int32_t r, int32_t g, int32_t b,
                                    int32_t a) {
  return {(r + b) >> 1, (g + b) >> 1, b, a};
}

// Moves the top bit of `offset` to `base`, and gives `offset` its sign.
void TransferBit(int32_t& offset, int32_t& base) {
  base = base >> 1 | (offset & 0x80);
  offset = (offset >> 1) & 0x3F;
  if (offset & 0x20) offset -= 0x40;
}

void Clamp(Endpoints& e, int32_t max, uint32_t channels) {
  for (auto& color : e.color) {
    for (uint32_t i = 0; i < channels; i++) {
      color[i] = std::clamp(color[i], 0, max);
    }
  }
}

// Mode 7: one color, and how much darker the other one is.
void ReadHighBaseScale(const std::array<int32_t, 8>& v, Endpoints& e) {
  const uint32_t code =
      Bit(v[0], 6) | Bit(v[0], 7) << 1 | Bit(v[1], 7) << 2 | Bit(v[2], 7) << 3;
  uint32_t major, mode;
  if ((code & 12) != 12) {
    major = code >> 2;
    mode = code & 3;
  } else if (code != 15) {
    major = code & 3;
    mode = 4;
  } else {
    major = 0;
    mode = 5;
  }
  int32_t red = v[0] & 0x3F;
  int32_t green = v[1] & 0x1F;
  int32_t blue = v[2] & 0x1F;
  int32_t scale = v[3] & 0x1F;
  const int32_t x0 = Bit(v[1], 6), x1 = Bit(v[1], 5);
  const int32_t x2 = Bit(v[2], 6), x3 = Bit(v[2], 5);
  const int32_t x4 = Bit(v[3], 7), x5 = Bit(v[3], 6), x6 = Bit(v[3], 5);
  // Each mode gives the spare bits to other channels.
  const uint32_t is = 1 << mode;
  if (is & 0x30) green |= x0 << 6;
  if (is & 0x3A) green |= x1 << 5;
  if (is & 0x30) blue |= x2 << 6;
  if (is & 0x3A) blue |= x3 << 5;
  if (is & 0x3D) scale |= x6 << 5;
  if (is & 0x2D) scale |= x5 << 6;
  if (is & 0x04) scale |= x4 << 7;
  if (is & 0x3B) red |= x4 << 6;
  if (is & 0x04) red |= x3 << 6;
  if (is & 0x10) red |= x5 << 7;
  if (is & 0x0F) red |= x2 << 7;
  if (is & 0x05) red |= x1 << 8;
  if (is & 0x0A) red |= x0 << 8;
  if (is & 0x05) red |= x0 << 9;
  if (is & 0x02) red |= x6 << 9;
  if (is & 0x01) red |= x3 << 10;
  if (is & 0x02) red |= x5 << 10;
  constexpr std::array<uint8_t, 6> kShift = {1, 1, 2, 3, 4, 5};
  const uint32_t shift = kShift[mode];
  red <<= shift;
  green <<= shift;
  blue <<= shift;
  scale <<= shift;
  if (mode != 5) {
    green = red - green;
    blue = red - blue;
  }
  if (major == 1) std::swap(red, green);
  if (major == 2) std::swap(red, blue);
  e.color[0] = {red - scale, green - scale, blue - scale, kHighOne};
  e.color[1] = {red, green, blue, kHighOne};
  e.isRgbHigh = e.isAlphaHigh = true;
  Clamp(e, 0xFFF, 3);
}

// Modes 11, 14 and 15.
void ReadHighRgb(const std::array<int32_t, 8>& v, Endpoints& e) {
  e.isRgbHigh = true;
  const uint32_t major = Bit(v[4], 7) | Bit(v[5], 7) << 1;
  if (major == 3) {
    e.color[0] = {v[0] << 4, v[2] << 4, (v[4] & 0x7F) << 5, 0};
    e.color[1] = {v[1] << 4, v[3] << 4, (v[5] & 0x7F) << 5, 0};
    return;
  }
  const uint32_t mode = Bit(v[1], 7) | Bit(v[2], 7) << 1 | Bit(v[3], 7) << 2;
  int32_t a = v[0] | Bit(v[1], 6) << 8;
  int32_t b0 = v[2] & 0x3F;
  int32_t b1 = v[3] & 0x3F;
  int32_t c = v[1] & 0x3F;
  const int32_t x0 = Bit(v[2], 6), x1 = Bit(v[3], 6), x2 = Bit(v[4], 6);
  const int32_t x3 = Bit(v[5], 6), x4 = Bit(v[4], 5), x5 = Bit(v[5], 5);
  const uint32_t is = 1 << mode;
  if (is & 0xA4) a |= x0 << 9;
  if (is & 0x08) a |= x2 << 9;
  if (is & 0x50) a |= x4 << 9;
  if (is & 0x50) a |= x5 << 10;
  if (is & 0xA0) a |= x1 << 10;
  if (is & 0xC0) a |= x2 << 11;
  if (is & 0x04) c |= x1 << 6;
  if (is & 0xE8) c |= x3 << 6;
  if (is & 0x20) c |= x2 << 7;
  if (is & 0x5B) {
    b0 |= x0 << 6;
    b1 |= x1 << 6;
  }
  if (is & 0x12) {
    b0 |= x2 << 7;
    b1 |= x3 << 7;
  }
  constexpr std::array<uint8_t, 8> kDBits = {7, 6, 7, 6, 5, 6, 5, 6};
  const int32_t sign = 1 << (kDBits[mode] - 1);
  const auto fnSigned = [&](int32_t d) {
    return ((d & (2 * sign - 1)) ^ sign) - sign;
  };
  const int32_t scale = 1 << ((mode >> 1) ^ 3);
  a *= scale;
  b0 *= scale;
  b1 *= scale;
  c *= scale;
  const int32_t d0 = fnSigned(v[4]) * scale;
  const int32_t d1 = fnSigned(v[5]) * scale;
  e.color[0] = {a - c, a - b0 - c - d0, a - b1 - c - d1, 0};
  e.color[1] = {a, a - b0, a - b1, 0};
  Clamp(e, 0xFFF, 3);
  for (auto& color : e.color) {
    if (major) std::swap(color[0], color[major]);
  }
}

void ReadHighAlpha(int32_t v6, int32_t v7, Endpoints& e) {
  e.isAlphaHigh = true;
  const uint32_t mode = Bit(v6, 7) | Bit(v7, 7) << 1;
  int32_t base = v6 & 0x7F;
  int32_t other = v7 & 0x7F;
  if (mode == 3) {
    base <<= 5;
    other <<= 5;
  } else {
    base |= (other << (mode + 1)) & 0x780;
    const int32_t sign = 32 >> mode;
    other = ((other & (0x3F >> mode)) ^ sign) - sign;
    base <<= 4 - mode;
    other = std::clamp(base + other * (1 << (4 - mode)), 0, 0xFFF);
  }
  e.color[0][3] = base;
  e.color[1][3] = other;
}

Endpoints ReadEndpoints(uint32_t mode, const uint8_t* values) {
  Endpoints e;
  std::array<int32_t, 8> v = {};
  std::copy_n(values, 2 * (mode / 4 + 1), v.begin());
  switch (mode) {
    case 0:  // Two grays.
      SetGray(e.color[0], v[0], 255);
      SetGray(e.color[1], v[1], 255);
      break;
    case 1: {  // A gray and how much lighter the other one is.
      const int32_t gray = v[0] >> 2 | (v[1] & 0xC0);
      SetGray(e.color[0], gray, 255);
      SetGray(e.color[1], std::min(gray + (v[1] & 0x3F), 255), 255);
      break;
    }
    case 2: {  // High range gray, large steps.
      const bool isOrdered = v[1] >= v[0];
      SetGray(e.color[0], isOrdered ? v[0] << 4 : (v[1] << 4) + 8, kHighOne);
      SetGray(e.color[1], isOrdered ? v[1] << 4 : (v[0] << 4) - 8, kHighOne);
      e.isRgbHigh = e.isAlphaHigh = true;
      break;
    }
    case 3: {  // High range gray, small steps.
      int32_t gray, step;
      if (v[0] & 0x80) {
        gray = (v[1] & 0xE0) << 4 | (v[0] & 0x7F) << 2;
        step = (v[1] & 0x1F) << 2;
      } else {
        gray = (v[1] & 0xF0) << 4 | (v[0] & 0x7F) << 1;
        step = (v[1] & 0x0F) << 1;
      }
      SetGray(e.color[0], gray, kHighOne);
      SetGray(e.color[1], std::min(gray + step, 0xFFF), kHighOne);
      e.isRgbHigh = e.isAlphaHigh = true;
      break;
    }
    case 4:  // Gray and alpha.
      SetGray(e.color[0], v[0], v[2]);
      SetGray(e.color[1], v[1], v[3]);
      break;
    case 5:  // Gray and alpha, each with an offset.
      TransferBit(v[1], v[0]);
      TransferBit(v[3], v[2]);
      SetGray(e.color[0], v[0], v[2]);
      SetGray(e.color[1], v[0] + v[1], v[2] + v[3]);
      Clamp(e, 255, 4);
      break;
    case 6:   // A color and a scale.
    case 10:  // The same with two alphas.
      e.color[0] = {v[0] * v[3] >> 8, v[1] * v[3] >> 8, v[2] * v[3] >> 8,
                    mode == 6 ? 255 : v[4]};
      e.color[1] = {v[0], v[1], v[2], mode == 6 ? 255 : v[5]};
      break;
    case 7:
      ReadHighBaseScale(v, e);
      break;
    case 8:   // Two colors.
    case 12:  // The same with alpha.
      if (mode == 8) v[6] = v[7] = 255;
      if (v[1] + v[3] + v[5] >= v[0] + v[2] + v[4]) {
        e.color[0] = {v[0], v[2], v[4], v[6]};
        e.color[1] = {v[1], v[3], v[5], v[7]};
      } else {
        e.color[0] = BlueContract(v[1], v[3], v[5], v[7]);
        e.color[1] = BlueContract(v[0], v[2], v[4], v[6]);
      }
      break;
    case 9:     // A color and an offset.
    case 13: {  // The same with alpha.
      TransferBit(v[1], v[0]);
      TransferBit(v[3], v[2]);
      TransferBit(v[5], v[4]);
      if (mode == 13) {
        TransferBit(v[7], v[6]);
      } else {
        v[6] = 255;
      }
      const int32_t r = v[0] + v[1], g = v[2] + v[3], b = v[4] + v[5];
      const int32_t alpha = v[6] + v[7];
      if (v[1] + v[3] + v[5] >= 0) {
        e.color[0] = {v[0], v[2], v[4], v[6]};
        e.color[1] = {r, g, b, alpha};
      } else {
        e.color[0] = BlueContract(r, g, b, alpha);
        e.color[1] = BlueContract(v[0], v[2], v[4], v[6]);
      }
      Clamp(e, 255, 4);
      break;
    }
    case 14:
      ReadHighRgb(v, e);
      e.color[0][3] = v[6];
      e.color[1][3] = v[7];
      break;
    case 15:
      ReadHighRgb(v, e);
      ReadHighAlpha(v[6], v[7], e);
      break;
    default:  // 11
      ReadHighRgb(v, e);
      e.color[0][3] = e.color[1][3] = kHighOne;
      e.isAlphaHigh = true;
      break;
  }
  return e;
}

// Apple's chips keep twelve bits of a plain value, and eight of an sRGB one.
uint8_t FromUnorm16(uint32_t value, bool srgb) {
  return srgb ? value >> 8 : ((value >> 4) * 255 + 2047) / 4095;
}

// A half float, which holds the values above 1 that an RGBA8 texture has not.
uint8_t FromHalf(uint32_t half) {
  if (half > 0x7C00) return 0;  // Below zero, or not a number.
  const uint32_t exponent = half >> 10;
  if (exponent >= 15) return 255;
  const uint32_t mantissa = (half & 0x3FF) | (exponent ? 0x400 : 0);
  const uint32_t shift = 25 - std::max(exponent, 1u);
  return (mantissa * 255 + (1u << (shift - 1))) >> shift;
}

// The scale of the high range endpoints, which is nearly logarithmic.
uint8_t FromHighRange(uint32_t value) {
  const uint32_t m = value & 0x7FF;
  const uint32_t mantissa = m < 512    ? 3 * m
                            : m < 1536 ? 4 * m - 512
                                       : 5 * m - 2048;
  return FromHalf(std::min((value >> 11) << 10 | mantissa >> 3, 0x7BFFu));
}

// -- Partitions: which pixel takes which pair of colors --

class Partition {
 public:
  Partition(uint32_t seed, uint32_t count, bool isSmallBlock)
      : mCount(count), mIsSmallBlock(isSmallBlock) {
    seed += (count - 1) * 1024;
    uint32_t p = seed;
    p ^= p >> 15;
    p -= p << 17;
    p += p << 7;
    p += p << 4;
    p ^= p >> 5;
    p += p << 16;
    p ^= p >> 7;
    p ^= p >> 3;
    p ^= p << 6;
    p ^= p >> 17;
    mRandom = p;
    const uint32_t sharp = (seed & 2) ? 4 : 5;
    const uint32_t wide = count == 3 ? 6 : 5;
    const uint32_t shiftX = (seed & 1) ? sharp : wide;
    const uint32_t shiftY = (seed & 1) ? wide : sharp;
    for (uint32_t i = 0; i < 4; i++) {
      const uint32_t x = (p >> (8 * i)) & 15;
      const uint32_t y = (p >> (8 * i + 4)) & 15;
      mX[i] = (x * x) >> shiftX;
      mY[i] = (y * y) >> shiftY;
    }
  }

  uint32_t Of(uint32_t x, uint32_t y) const {
    if (mCount == 1) return 0;
    if (mIsSmallBlock) {
      x *= 2;
      y *= 2;
    }
    uint32_t best = 0;
    uint32_t most = 0;
    for (uint32_t i = 0; i < mCount; i++) {
      const uint32_t value =
          (mX[i] * x + mY[i] * y + (mRandom >> (14 - 4 * i))) & 63;
      if (!i || value > most) {
        best = i;
        most = value;
      }
    }
    return best;
  }

 private:
  uint32_t mCount;
  bool mIsSmallBlock;
  uint32_t mRandom;
  std::array<uint32_t, 4> mX;
  std::array<uint32_t, 4> mY;
};

// -- Blocks --

using Pixel = std::array<uint8_t, 4>;
using Pixels = std::array<Pixel, kMaxBlockSide * kMaxBlockSide>;

constexpr Pixel kError = {255, 0, 255, 255};

// False for a block that means nothing. All its pixels have the error color.
bool DecodeBlock(const Bits& bits, uint32_t blockWidth, uint32_t blockHeight,
                 bool srgb, Pixels& out) {
  const uint32_t pixels = blockWidth * blockHeight;
  const uint32_t mode = bits.Read(0, 11);

  if ((mode & 0x1FF) == 0x1FC) {  // One color for the whole block.
    if (bits.Read(10, 2) != 3) return false;
    const uint32_t left = bits.Read(12, 13), right = bits.Read(25, 13);
    const uint32_t top = bits.Read(38, 13), bottom = bits.Read(51, 13);
    const bool isEverywhere = (left & right & top & bottom) == 0x1FFF;
    if (!isEverywhere && (left >= right || top >= bottom)) return false;
    const bool isHigh = Bit(mode, 9);
    if (isHigh && srgb) return false;
    Pixel color;
    for (uint32_t i = 0; i < 4; i++) {
      const uint32_t value = bits.Read(64 + 16 * i, 16);
      color[i] = isHigh ? FromHalf(value) : FromUnorm16(value, srgb);
    }
    std::fill_n(out.begin(), pixels, color);
    return true;
  }

  Grid grid;
  if (!ReadGrid(mode, blockWidth, blockHeight, &grid)) return false;
  const uint32_t partitions = bits.Read(11, 2) + 1;
  if (partitions == 4 && grid.planes == 2) return false;

  // The color modes. What does not fit at the start lies below the weights.
  std::array<uint32_t, kMaxPartitions> modes;
  uint32_t end = 128 - grid.bits;
  uint32_t start = 17;
  if (partitions == 1) {
    modes[0] = bits.Read(13, 4);
  } else {
    start = 29;
    const uint32_t kind = bits.Read(23, 2);
    if (!kind) {
      modes.fill(bits.Read(25, 4));
    } else {
      const uint32_t more = 3 * partitions - 4;
      end -= more;
      const uint32_t packed = bits.Read(25, 4) | bits.Read(end, more) << 4;
      for (uint32_t i = 0; i < partitions; i++) {
        modes[i] = (kind - 1 + Bit(packed, i)) << 2 |
                   ((packed >> (partitions + 2 * i)) & 3);
      }
    }
  }
  uint32_t secondPlane = 4;
  if (grid.planes == 2) {
    end -= 2;
    secondPlane = bits.Read(end, 2);
  }

  // The colors take the finest range that fits between the two.
  uint32_t values = 0;
  for (uint32_t i = 0; i < partitions; i++) values += 2 * (modes[i] / 4 + 1);
  if (values > kMaxColorValues) return false;
  size_t range = kRanges.size();
  while (
      range > kFirstColorRange &&
      (end < start || SequenceBits(values, kRanges[range - 1]) > end - start)) {
    range--;
  }
  if (range == kFirstColorRange) return false;
  range--;

  std::array<uint8_t, kMaxColorValues> colors;
  ReadSequence(bits, start, values, kRanges[range], colors.data());
  for (uint32_t i = 0; i < values; i++) {
    colors[i] = kTables.color[range][colors[i]];
  }
  std::array<Endpoints, kMaxPartitions> endpoints;
  const uint8_t* next = colors.data();
  for (uint32_t i = 0; i < partitions; i++) {
    Endpoints& e = endpoints[i] = ReadEndpoints(modes[i], next);
    next += 2 * (modes[i] / 4 + 1);
    for (auto& color : e.color) {
      for (uint32_t c = 0; c < 4; c++) {
        const bool isHigh = c == 3 ? e.isAlphaHigh : e.isRgbHigh;
        color[c] = isHigh ? color[c] << 4
                   : srgb ? color[c] << 8 | 0x80
                          : color[c] * 257;
      }
    }
  }

  // Zeros after the weights, for the neighbors of the last row and column.
  std::array<uint8_t, kMaxWeights + 2 * (kMaxBlockSide + 1)> weights = {};
  ReadSequence(bits.Reversed(), 0, grid.width * grid.height * grid.planes,
               kRanges[grid.range], weights.data());
  for (uint32_t i = 0; i < grid.width * grid.height * grid.planes; i++) {
    weights[i] = kTables.weight[grid.range][weights[i]];
  }

  const Partition partition(bits.Read(13, 10), partitions, pixels < 31);
  const uint32_t scaleX = (1024 + blockWidth / 2) / (blockWidth - 1);
  const uint32_t scaleY = (1024 + blockHeight / 2) / (blockHeight - 1);
  Pixel* pixel = out.data();
  for (uint32_t y = 0; y < blockHeight; y++) {
    const uint32_t gridY = (scaleY * y * (grid.height - 1) + 32) >> 6;
    for (uint32_t x = 0; x < blockWidth; x++, pixel++) {
      const uint32_t gridX = (scaleX * x * (grid.width - 1) + 32) >> 6;
      const uint32_t fx = gridX & 15;
      const uint32_t fy = gridY & 15;
      const uint32_t w11 = (fx * fy + 8) >> 4;
      const uint32_t w10 = fy - w11;
      const uint32_t w01 = fx - w11;
      const uint32_t w00 = 16 - fx - fy + w11;
      const uint32_t row = grid.width * grid.planes;
      const uint8_t* w =
          &weights[(gridY >> 4) * row + (gridX >> 4) * grid.planes];
      std::array<int32_t, 2> weight;
      for (uint32_t p = 0; p < grid.planes; p++, w++) {
        weight[p] = (w[0] * w00 + w[grid.planes] * w01 + w[row] * w10 +
                     w[row + grid.planes] * w11 + 8) >>
                    4;
      }
      const Endpoints& e = endpoints[partition.Of(x, y)];
      if (srgb && (e.isRgbHigh || e.isAlphaHigh)) {
        *pixel = kError;
        continue;
      }
      for (uint32_t c = 0; c < 4; c++) {
        const int32_t t = weight[c == secondPlane ? 1 : 0];
        const uint32_t value =
            (e.color[0][c] * (64 - t) + e.color[1][c] * t + 32) >> 6;
        const bool isHigh = c == 3 ? e.isAlphaHigh : e.isRgbHigh;
        (*pixel)[c] = isHigh ? FromHighRange(value) : FromUnorm16(value, srgb);
      }
    }
  }
  return true;
}

}  // namespace

void DecodeAstc(const uint8_t* blocks, uint32_t width, uint32_t height,
                uint32_t blockWidth, uint32_t blockHeight, bool srgb,
                uint8_t* out) {
  Pixels pixels;
  for (uint32_t top = 0; top < height; top += blockHeight) {
    const uint32_t rows = std::min(blockHeight, height - top);
    for (uint32_t left = 0; left < width; left += blockWidth) {
      const uint32_t columns = std::min(blockWidth, width - left);
      if (!DecodeBlock(Bits(blocks), blockWidth, blockHeight, srgb, pixels)) {
        pixels.fill(kError);
      }
      blocks += kAstcBlockBytes;
      for (uint32_t y = 0; y < rows; y++) {
        memcpy(out + (size_t(top + y) * width + left) * 4,
               &pixels[y * blockWidth], columns * sizeof(Pixel));
      }
    }
  }
}

}  // namespace mozilla::webgl
