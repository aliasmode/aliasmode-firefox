/* -*- Mode: C++; tab-width: 8; indent-tabs-mode: nil; c-basic-offset: 2 -*-
 * vim: set ts=8 sts=2 et sw=2 tw=80:
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

// The functions of glibc 2.41 and later on x64: sinf(), cosf() and powf() are
// those of Arm's optimized-routines, with FMA3. Of the others 998 of 1,000
// results are the nearest number, and these are.

#include <algorithm>
#include <utility>

#include "ClaimedMathLibrary.h"

namespace ClaimedMath {

namespace {

constexpr double kHalfPi = 0x1.921fb54442d18p+0;

// A number as the sum of two.
struct Two {
  double head;
  double tail;
};
MOZ_ALWAYS_INLINE Two Sum(double a, double b) {
  const double s = a + b;
  const double t = s - a;
  return {s, (a - (s - t)) + (b - t)};
}
// The same, for |a| >= |b|.
MOZ_ALWAYS_INLINE Two Normalized(double a, double b) {
  const double s = a + b;
  return {s, b - (s - a)};
}
MOZ_ALWAYS_INLINE Two operator+(Two a, Two b) {
  Two s = Sum(a.head, b.head);
  const Two t = Sum(a.tail, b.tail);
  s = Normalized(s.head, s.tail + t.head);
  return Normalized(s.head, s.tail + t.tail);
}
MOZ_ALWAYS_INLINE Two operator-(Two a) { return {-a.head, -a.tail}; }
MOZ_ALWAYS_INLINE Two operator*(Two a, Two b) {
  const double p = a.head * b.head;
  const double rest = Fma(a.head, b.head, -p);
  return Normalized(p, rest + (a.head * b.tail + a.tail * b.head));
}
MOZ_ALWAYS_INLINE Two operator*(Two a, double b) { return a * Two{b, 0}; }

// clang-format off
// clang-format off
// -1 / 11!, 1 / 9!, ... -1 / 3!, and the next ones in one number each.
constexpr auto kSin = std::to_array<Two>({
    {-0x1.ae64567f544e4p-26, 0x1.c062e06d1f209p-80},
    {0x1.71de3a556c734p-19, -0x1.c154f8ddc6cp-73},
    {-0x1.a01a01a01a01ap-13, -0x1.a01a01a01a01ap-73},
    {0x1.1111111111111p-7, 0x1.1111111111111p-63},
    {-0x1.5555555555555p-3, -0x1.5555555555555p-57},
});
constexpr auto kSinRest = std::to_array<double>({
    0x1.3f3ccdd165fa9p-84, -0x1.761b41316381ap-75, 0x1.71b8ef6dcf572p-66,
    -0x1.2f49b46814157p-57, 0x1.952c77030ad4ap-49, -0x1.ae7f3e733b81fp-41,
    0x1.6124613a86d09p-33,
});
// 1 / 12!, -1 / 10!, ... -1 / 2!
constexpr auto kCos = std::to_array<Two>({
    {0x1.1eed8eff8d898p-29, -0x1.2aec959e14c06p-83},
    {-0x1.27e4fb7789f5cp-22, -0x1.cbbc05b4fa99ap-76},
    {0x1.a01a01a01a01ap-16, 0x1.a01a01a01a01ap-76},
    {-0x1.6c16c16c16c17p-10, 0x1.f49f49f49f49fp-65},
    {0x1.5555555555555p-5, 0x1.5555555555555p-59},
    {-0x1p-1, 0},
});
constexpr auto kCosRest = std::to_array<double>({
    -0x1.88e85fc6a4e5ap-89, 0x1.f2cf01972f578p-80, -0x1.0ce396db7f853p-70,
    0x1.e542ba4020225p-62, -0x1.6827863b97d97p-53, 0x1.ae7f3e733b81fp-45,
    -0x1.93974a8c07c9dp-37,
});
// 2^(i / 32) without its exponent.
constexpr auto kPower = std::to_array<uint64_t>({
    0x3ff0000000000000, 0x3fefd9b0d3158574, 0x3fefb5586cf9890f,
    0x3fef9301d0125b51, 0x3fef72b83c7d517b, 0x3fef54873168b9aa,
    0x3fef387a6e756238, 0x3fef1e9df51fdee1, 0x3fef06fe0a31b715,
    0x3feef1a7373aa9cb, 0x3feedea64c123422, 0x3feece086061892d,
    0x3feebfdad5362a27, 0x3feeb42b569d4f82, 0x3feeab07dd485429,
    0x3feea47eb03a5585, 0x3feea09e667f3bcd, 0x3fee9f75e8ec5f74,
    0x3feea11473eb0187, 0x3feea589994cce13, 0x3feeace5422aa0db,
    0x3feeb737b0cdc5e5, 0x3feec49182a3f090, 0x3feed503b23e255d,
    0x3feee89f995ad3ad, 0x3feeff76f2fb5e47, 0x3fef199bdd85529c,
    0x3fef3720dcef9069, 0x3fef5818dcfba487, 0x3fef7c97337b9b5f,
    0x3fefa4afa2a490da, 0x3fefd0765b6e4540,
});
// clang-format on

// 1/c and log2(c) for powf().
struct ShortLog {
  double inverse;
  double log;
};
constexpr auto kShortLog = std::to_array<ShortLog>({
    {0x1.661ec79f8f3bep+0, -0x1.efec65b963019p-2},
    {0x1.571ed4aaf883dp+0, -0x1.b0b6832d4fca4p-2},
    {0x1.49539f0f010bp+0, -0x1.7418b0a1fb77bp-2},
    {0x1.3c995b0b80385p+0, -0x1.39de91a6dcf7bp-2},
    {0x1.30d190c8864a5p+0, -0x1.01d9bf3f2b631p-2},
    {0x1.25e227b0b8eap+0, -0x1.97c1d1b3b7afp-3},
    {0x1.1bb4a4a1a343fp+0, -0x1.2f9e393af3c9fp-3},
    {0x1.12358f08ae5bap+0, -0x1.960cbbf788d5cp-4},
    {0x1.0953f419900a7p+0, -0x1.a6f9db6475fcep-5},
    {0x1p+0, 0},
    {0x1.e608cfd9a47acp-1, 0x1.338ca9f24f53dp-4},
    {0x1.ca4b31f026aap-1, 0x1.476a9543891bap-3},
    {0x1.b2036576afce6p-1, 0x1.e840b4ac4e4d2p-3},
    {0x1.9c2d163a1aa2dp-1, 0x1.40645f0c6651cp-2},
    {0x1.886e6037841edp-1, 0x1.88e9c2c1b9ff8p-2},
    {0x1.767dcf5534862p-1, 0x1.ce0a44eb17bccp-2},
});

struct Linux {
  struct SineAndCosineInTwo {
    Two sine;
    Two cosine;
  };

  // Twice as exact as the result.
  MOZ_ALWAYS_INLINE static SineAndCosineInTwo Exactly(double x) {
    const double ax = std::abs(x);
    Reduced a = {ax, 0, 0};
    if (ax > 0x1.921fb54442d18p-1) {
      a = ReduceByHalfPi(ax);
    }
    const Two r = Normalized(a.r, a.rest);
    const Two z = r * r;
    double rest = Polynomial(kSinRest, z.head) * z.head;
    Two sine = Normalized(kSin[0].head, kSin[0].tail + rest);
    for (size_t i = 1; i < kSin.size(); i++) {
      sine = kSin[i] + sine * z;
    }
    sine = r + sine * z * r;
    rest = Polynomial(kCosRest, z.head) * z.head;
    Two cosine = Normalized(kCos[0].head, kCos[0].tail + rest);
    for (size_t i = 1; i < kCos.size(); i++) {
      cosine = kCos[i] + cosine * z;
    }
    cosine = Two{1, 0} + cosine * z;
    if (a.quadrant & 1) {
      std::swap(sine, cosine);
    }
    return {(x < 0) != (a.quadrant >= 2) ? -sine : sine,
            a.quadrant == 1 || a.quadrant == 2 ? -cosine : cosine};
  }

  MOZ_ALWAYS_INLINE static double Sin(double x) {
    return std::abs(x) < 0x1p-27 ? x : Exactly(x).sine.head;
  }

  MOZ_ALWAYS_INLINE static SineAndCosine<double> SinAndCos(double x) {
    const SineAndCosineInTwo a = Exactly(x);
    return {std::abs(x) < 0x1p-27 ? x : a.sine.head, a.cosine.head};
  }

  MOZ_ALWAYS_INLINE static double Tan(double x) {
    if (std::abs(x) < 0x1p-27) {
      return x;
    }
    const SineAndCosineInTwo a = Exactly(x);
    const double q = a.sine.head / a.cosine.head;
    return q + (a.sine + -(a.cosine * q)).head / a.cosine.head;
  }

  // The inverse functions: one step of Newton's method from the result of
  // another library, which is wrong by one bit at most.
  MOZ_ALWAYS_INLINE static double Atan(double x) {
    const double y = std::atan(x);
    if (std::abs(x) < 0x1p-27 || std::abs(x) > 0x1p54) {
      return y;
    }
    const SineAndCosineInTwo a = Exactly(y);
    return y +
           (a.cosine * x + -a.sine).head / (a.cosine.head + x * a.sine.head);
  }

  MOZ_ALWAYS_INLINE static double Atan2(double y, double x) {
    const double angle = std::atan2(y, x);
    const SineAndCosineInTwo a = Exactly(angle);
    return angle + (a.cosine * y + -(a.sine * x)).head /
                       (a.cosine.head * x + a.sine.head * y);
  }

  MOZ_ALWAYS_INLINE static double Hypot(double x, double y) {
    const double a = std::max(std::abs(x), std::abs(y));
    const double b = std::min(std::abs(x), std::abs(y));
    const double root = std::sqrt(a * a + b * b);
    double t;
    double u;
    if (root <= 2.0 * b) {
      const double delta = root - b;
      t = a * (2.0 * delta - a);
      u = (delta - 2.0 * (a - b)) * delta;
    } else {
      const double delta = root - a;
      t = 2.0 * delta * (a - 2.0 * b);
      u = (4.0 * delta - b) * b + delta * delta;
    }
    return root - (t + u) / (2.0 * root);
  }

  // The sine and the cosine of r in [-pi/4, pi/4], good enough for a float.
  MOZ_ALWAYS_INLINE static double ShortSin(double r) {
    const double z = r * r;
    const double cube = r * z;
    return Fma(cube * z, Fma(z, -0x1.994eb3774cf24p-13, 0x1.1107605230bc4p-7),
               Fma(cube, -0x1.555545995a603p-3, r));
  }

  MOZ_ALWAYS_INLINE static double ShortCos(double r) {
    const double z = r * r;
    const double fourth = z * z;
    return Fma(
        fourth * z, Fma(z, 0x1.99343027bf8c3p-16, -0x1.6c087e89a359dp-10),
        Fma(fourth, 0x1.55553e1068f19p-5, Fma(z, -0x1.ffffffd0c621cp-2, 1.0)));
  }

  MOZ_ALWAYS_INLINE static SineAndCosine<float> SinAndCosf(float x) {
    // The comparison is one of the upper bits.
    if (std::abs(x) < 0x1.9p-1f) {
      if (std::abs(x) < 0x1p-12f) {
        return {x, 1};
      }
      return {static_cast<float>(ShortSin(x)), static_cast<float>(ShortCos(x))};
    }
    int n;
    double r;
    if (std::abs(x) < 120) {
      n = (static_cast<int>(x * 0x1.45f306dc9c883p+23) + 0x800000) >> 24;
      r = Fma(-n, kHalfPi, double{x});
    } else {
      // 96 bits of 2/pi, without those that only add whole turns.
      const uint32_t bits = std::bit_cast<uint32_t>(x);
      const size_t at = 141 - (bits >> 26 & 15);
      const unsigned __int128 part =
          (static_cast<unsigned __int128>(EightBytesOfTwoOverPi(at + 8)) << 64 |
           EightBytesOfTwoOverPi(at)) >>
          2;
      const uint32_t m = ((bits & 0x7fffff) | 0x800000) << (bits >> 23 & 7);
      const uint64_t turns = static_cast<uint64_t>(part * m >> 32);
      const uint64_t whole = (turns + (uint64_t{1} << 61)) >> 62;
      n = static_cast<int>(whole);
      r = static_cast<double>(static_cast<int64_t>(turns - (whole << 62))) *
          0x1.921fb54442d18p-62;
      if (x < 0) {
        n = -n;
        r = -r;
      }
    }
    const double sine = n & 1 ? ShortCos(r) : ShortSin(r);
    const double cosine = n & 1 ? ShortSin(r) : ShortCos(r);
    return {static_cast<float>(NegateIf(n & 2, sine)),
            static_cast<float>(NegateIf((n + 1) & 2, cosine))};
  }

  MOZ_ALWAYS_INLINE static float Powf(float x, float y) {
    const uint32_t bits = std::bit_cast<uint32_t>(x);
    const uint32_t offset = bits - 0x3f330000;
    const size_t i = offset >> 19 & 15;
    const uint32_t exponent = offset & 0xff800000;
    const double z = std::bit_cast<float>(bits - exponent);
    // log2(x)
    const double r = Fma(z, kShortLog[i].inverse, -1.0);
    const double square = r * r;
    const double q =
        Fma(Fma(0x1.ec70a6ca7baddp-2, r, -0x1.7154748bef6c8p-1), square,
            Fma(0x1.71547652ab82bp0, r,
                kShortLog[i].log + (static_cast<int32_t>(exponent) >> 23)));
    const double log = Fma(Fma(0x1.27616c9496e0bp-2, r, -0x1.71969a075c67ap-2),
                           square * square, q);
    // 2^(y log2(x)), in steps of 1/32
    constexpr double kShift = 0x1.8p+47;
    const double power = y * log;
    const double shifted = power + kShift;
    const uint64_t n = Bits(shifted);
    const double rest = power - (shifted - kShift);
    const double scale = Double(kPower[n & 31] + (n << 47));
    const double p = Fma(Fma(0x1.c6af84b912394p-5, rest, 0x1.ebfce50fac4f3p-3),
                         rest * rest, Fma(0x1.62e42ff0c52d6p-1, rest, 1.0));
    return static_cast<float>(p * scale);
  }
};

}  // namespace

const Library& LinuxLibrary() { return LibraryOf<Linux>(); }

}  // namespace ClaimedMath
