/* -*- Mode: C++; tab-width: 8; indent-tabs-mode: nil; c-basic-offset: 2 -*-
 * vim: set ts=8 sts=2 et sw=2 tw=80:
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

// Every Fma() is one rounding and every other operation has its own, in the
// order that the libraries have. A compiler that joins or splits one changes
// last bits.

#ifndef ClaimedMathLibrary_h
#define ClaimedMathLibrary_h

#include <array>
#include <bit>
#include <cmath>
#include <cstdint>

#include "ClaimedMath.h"
#include "mozilla/Attributes.h"
#include "mozilla/SSE.h"

namespace ClaimedMath {

// The functions of one library, each for the numbers that ClaimedMath.cpp hands
// to it.
struct Library {
  double (*sin)(double);
  SineAndCosine<double> (*sin_and_cos)(double);
  double (*tan)(double);
  double (*atan)(double);
  double (*atan2)(double, double);
  double (*hypot)(double, double);
  SineAndCosine<float> (*sin_and_cosf)(float);
  // Null where these are the function above, or where 9,990 of 10,000 results
  // are those with double precision, rounded.
  float (*sinf)(float) = nullptr;
  float (*cosf)(float) = nullptr;
  float (*tanf)(float) = nullptr;
  float (*asinf)(float) = nullptr;
  float (*acosf)(float) = nullptr;
  float (*atanf)(float) = nullptr;
  float (*atan2f)(float, float) = nullptr;
  float (*expf)(float) = nullptr;
  float (*logf)(float) = nullptr;
  float (*powf)(float, float) = nullptr;
  float (*cbrtf)(float) = nullptr;
};

const Library& WindowsLibrary();
const Library& MacLibrary();
const Library& LinuxLibrary();

inline constexpr uint64_t kSignBit = 0x8000000000000000;
inline constexpr uint64_t kFractionBits = 0x000fffffffffffff;

MOZ_ALWAYS_INLINE uint64_t Bits(double x) { return std::bit_cast<uint64_t>(x); }
MOZ_ALWAYS_INLINE double Double(uint64_t bits) {
  return std::bit_cast<double>(bits);
}
MOZ_ALWAYS_INLINE int Exponent(double x) {
  return static_cast<int>(Bits(x) >> 52) & 0x7ff;
}
MOZ_ALWAYS_INLINE double Fma(double a, double b, double c) {
  return __builtin_fma(a, b, c);
}
MOZ_ALWAYS_INLINE float Fma(float a, float b, float c) {
  return __builtin_fmaf(a, b, c);
}
// |x| without the lower half of its bits.
MOZ_ALWAYS_INLINE double Head(double x) {
  return Double(Bits(x) & 0xffffffff00000000);
}
MOZ_ALWAYS_INLINE double NegateIf(bool negate, double x) {
  return Double(Bits(x) ^ (negate ? kSignBit : 0));
}

// a[0] x^(n-1) + ... + a[n-1]
template <size_t n>
MOZ_ALWAYS_INLINE double Polynomial(const std::array<double, n>& a, double x) {
  double sum = a[0];
  for (size_t i = 1; i < n; i++) {
    sum = Fma(sum, x, a[i]);
  }
  return sum;
}

// clang-format off
// 2^(i / 128)
inline constexpr auto kPowers = std::to_array<double>({
    0x1p+0, 0x1.0163da9fb3335p+0, 0x1.02c9a3e778061p+0,
    0x1.04315e86e7f85p+0, 0x1.059b0d3158574p+0, 0x1.0706b29ddf6dep+0,
    0x1.0874518759bc8p+0, 0x1.09e3ecac6f383p+0, 0x1.0b5586cf9890fp+0,
    0x1.0cc922b7247f7p+0, 0x1.0e3ec32d3d1a2p+0, 0x1.0fb66affed31bp+0,
    0x1.11301d0125b51p+0, 0x1.12abdc06c31ccp+0, 0x1.1429aaea92dep+0,
    0x1.15a98c8a58e51p+0, 0x1.172b83c7d517bp+0, 0x1.18af9388c8deap+0,
    0x1.1a35beb6fcb75p+0, 0x1.1bbe084045cd4p+0, 0x1.1d4873168b9aap+0,
    0x1.1ed5022fcd91dp+0, 0x1.2063b88628cd6p+0, 0x1.21f49917ddc96p+0,
    0x1.2387a6e756238p+0, 0x1.251ce4fb2a63fp+0, 0x1.26b4565e27cddp+0,
    0x1.284dfe1f56381p+0, 0x1.29e9df51fdee1p+0, 0x1.2b87fd0dad99p+0,
    0x1.2d285a6e4030bp+0, 0x1.2ecafa93e2f56p+0, 0x1.306fe0a31b715p+0,
    0x1.32170fc4cd831p+0, 0x1.33c08b26416ffp+0, 0x1.356c55f929ff1p+0,
    0x1.371a7373aa9cbp+0, 0x1.38cae6d05d866p+0, 0x1.3a7db34e59ff7p+0,
    0x1.3c32dc313a8e5p+0, 0x1.3dea64c123422p+0, 0x1.3fa4504ac801cp+0,
    0x1.4160a21f72e2ap+0, 0x1.431f5d950a897p+0, 0x1.44e086061892dp+0,
    0x1.46a41ed1d0057p+0, 0x1.486a2b5c13cdp+0, 0x1.4a32af0d7d3dep+0,
    0x1.4bfdad5362a27p+0, 0x1.4dcb299fddd0dp+0, 0x1.4f9b2769d2ca7p+0,
    0x1.516daa2cf6642p+0, 0x1.5342b569d4f82p+0, 0x1.551a4ca5d920fp+0,
    0x1.56f4736b527dap+0, 0x1.58d12d497c7fdp+0, 0x1.5ab07dd485429p+0,
    0x1.5c9268a5946b7p+0, 0x1.5e76f15ad2148p+0, 0x1.605e1b976dc09p+0,
    0x1.6247eb03a5585p+0, 0x1.6434634ccc32p+0, 0x1.6623882552225p+0,
    0x1.68155d44ca973p+0, 0x1.6a09e667f3bcdp+0, 0x1.6c012750bdabfp+0,
    0x1.6dfb23c651a2fp+0, 0x1.6ff7df9519484p+0, 0x1.71f75e8ec5f74p+0,
    0x1.73f9a48a58174p+0, 0x1.75feb564267c9p+0, 0x1.780694fde5d3fp+0,
    0x1.7a11473eb0187p+0, 0x1.7c1ed0130c132p+0, 0x1.7e2f336cf4e62p+0,
    0x1.80427543e1a12p+0, 0x1.82589994cce13p+0, 0x1.8471a4623c7adp+0,
    0x1.868d99b4492edp+0, 0x1.88ac7d98a6699p+0, 0x1.8ace5422aa0dbp+0,
    0x1.8cf3216b5448cp+0, 0x1.8f1ae99157736p+0, 0x1.9145b0b91ffc6p+0,
    0x1.93737b0cdc5e5p+0, 0x1.95a44cbc8520fp+0, 0x1.97d829fde4e5p+0,
    0x1.9a0f170ca07bap+0, 0x1.9c49182a3f09p+0, 0x1.9e86319e32323p+0,
    0x1.a0c667b5de565p+0, 0x1.a309bec4a2d33p+0, 0x1.a5503b23e255dp+0,
    0x1.a799e1330b358p+0, 0x1.a9e6b5579fdbfp+0, 0x1.ac36bbfd3f37ap+0,
    0x1.ae89f995ad3adp+0, 0x1.b0e07298db666p+0, 0x1.b33a2b84f15fbp+0,
    0x1.b59728de5593ap+0, 0x1.b7f76f2fb5e47p+0, 0x1.ba5b030a1064ap+0,
    0x1.bcc1e904bc1d2p+0, 0x1.bf2c25bd71e09p+0, 0x1.c199bdd85529cp+0,
    0x1.c40ab5fffd07ap+0, 0x1.c67f12e57d14bp+0, 0x1.c8f6d9406e7b5p+0,
    0x1.cb720dcef9069p+0, 0x1.cdf0b555dc3fap+0, 0x1.d072d4a07897cp+0,
    0x1.d2f87080d89f2p+0, 0x1.d5818dcfba487p+0, 0x1.d80e316c98398p+0,
    0x1.da9e603db3285p+0, 0x1.dd321f301b46p+0, 0x1.dfc97337b9b5fp+0,
    0x1.e264614f5a129p+0, 0x1.e502ee78b3ff6p+0, 0x1.e7a51fbc74c83p+0,
    0x1.ea4afa2a490dap+0, 0x1.ecf482d8e67f1p+0, 0x1.efa1bee615a27p+0,
    0x1.f252b376bba97p+0, 0x1.f50765b6e454p+0, 0x1.f7bfdad9cbe14p+0,
    0x1.fa7c1819e90d8p+0, 0x1.fd3c22b8f71f1p+0,
});
// clang-format on

// 2^(n / 128)
MOZ_ALWAYS_INLINE double PowerOfTwo(int n) {
  return Double(Bits(kPowers[static_cast<size_t>(n & 127)]) +
                (static_cast<uint64_t>(n >> 7) << 52));
}

// |x| = n pi/2 + r + rest, and |quadrant| = n modulo 4.
struct Reduced {
  double r;
  double rest;
  int quadrant;
};

// 2/pi, from its lowest byte.
// clang-format off
inline constexpr auto kTwoOverPi = std::to_array<uint8_t>({
    0xe0, 0xf1, 0x1b, 0xc1, 0x0c, 0x58, 0x21, 0x74, 0x35, 0x7e, 0xc4, 0x7e,
    0xed, 0xaf, 0xa9, 0x4b, 0x4a, 0x29, 0xde, 0xe7, 0x1c, 0xf4, 0xec, 0xc5,
    0x97, 0xaf, 0x1f, 0xeb, 0x9e, 0xd4, 0xb5, 0xa8, 0x7f, 0x79, 0x9a, 0xfd,
    0x18, 0x3d, 0xdd, 0x26, 0x2c, 0x9f, 0x3c, 0xfb, 0xd9, 0xb4, 0x7d, 0xb4,
    0x29, 0x68, 0x2d, 0x46, 0xbc, 0xbc, 0x3f, 0x60, 0x16, 0x78, 0xff, 0x5f,
    0xe2, 0x7f, 0xec, 0xa0, 0xe4, 0xf7, 0x2e, 0x7e, 0x11, 0x72, 0xd2, 0xe7,
    0x4c, 0x0d, 0xe6, 0x58, 0x47, 0xe6, 0x04, 0xf9, 0x7d, 0xd1, 0x9a, 0xc0,
    0x71, 0xa6, 0x13, 0x12, 0xed, 0xba, 0xd4, 0xd7, 0x08, 0xa2, 0xfb, 0x9c,
    0xa6, 0xc4, 0x72, 0xac, 0x77, 0xf8, 0x73, 0x48, 0x46, 0x27, 0xa8, 0xbb,
    0x24, 0x19, 0x80, 0x4b, 0x37, 0x09, 0xe9, 0xb8, 0x91, 0xdc, 0x86, 0x15,
    0xef, 0x7a, 0xaf, 0x8e, 0x45, 0xf9, 0x07, 0x41, 0x0e, 0xf1, 0x64, 0x56,
    0x8a, 0x6d, 0x03, 0x77, 0xd3, 0xd4, 0x47, 0x5f, 0x9d, 0xf0, 0xa7, 0x54,
    0x10, 0x39, 0xb9, 0x0d, 0xe6, 0x8b, 0x02, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00,
});
// clang-format on

MOZ_ALWAYS_INLINE uint64_t EightBytesOfTwoOverPi(size_t at) {
  uint64_t word = 0;
  for (size_t i = 8; i-- > 0;) {
    word = word << 8 | kTwoOverPi[at + i];
  }
  return word;
}

// The reduction of the C library of Windows, for x > 0.
MOZ_ALWAYS_INLINE Reduced ReduceByHalfPi(double x) {
  if (x < 2e7) {
    // Boldo, Daumas and Li.
    constexpr double kShift = 0x1.8p52;
    const double z = Fma(x, 0x1.45f306dc9c883p-1, kShift) - kShift;
    const double u = Fma(-z, 0x1.921fb54442d18p0, x);
    const double p1 = z * 0x1.1a62633145cp-54;
    const double p2 = Fma(z, 0x1.1a62633145cp-54, -p1);
    const double t1 = u - p1;
    const double t2 = (u - t1) - p1;
    const double r = Fma(-z, 0x1.1a62633145cp-54, u);
    const double rest = (t1 - r) + t2 - p2;
    return {r, Fma(-z, 0x1.b839a252049cp-104, rest), static_cast<int>(z) & 3};
  }
  // Payne and Hanek, with 192 bits of 2/pi.
  const int exponent = Exponent(x) - 1023;
  const size_t at = static_cast<size_t>(134 - exponent / 8);
  const uint64_t m = (Bits(x) & kFractionBits) | (kFractionBits + 1);
  unsigned __int128 product =
      static_cast<unsigned __int128>(EightBytesOfTwoOverPi(at)) * m;
  uint64_t low = static_cast<uint64_t>(product);
  product = static_cast<unsigned __int128>(EightBytesOfTwoOverPi(at + 8)) * m +
            static_cast<uint64_t>(product >> 64);
  uint64_t middle = static_cast<uint64_t>(product);
  uint64_t high =
      static_cast<uint64_t>(product >> 64) + EightBytesOfTwoOverPi(at + 16) * m;
  const int bit = exponent % 8;
  int quadrant = static_cast<int>(high >> (54 - bit));
  const bool negative = (high >> (53 - bit)) & 1;
  if (negative) {
    high = ~high;
    middle = ~middle;
    low = ~low;
    quadrant++;
  }
  const int above = bit + 10;
  high = high << above >> above;
  int e = above - 64;
  if (!high) {
    high = middle;
    middle = low;
    low = 0;
    e -= 64;
  }
  const int top = 63 - std::countl_zero(high);
  e += top;
  if (const int shift = top - 52; shift > 0) {
    middle = middle >> shift | high << (64 - shift);
    high >>= shift;
  } else if (shift < 0) {
    high = high << -shift | middle >> (64 + shift);
    middle = middle << -shift | low >> (64 + shift);
  }
  const uint64_t sign = negative ? kSignBit : 0;
  const double hi = Double((high & kFractionBits) | sign |
                           static_cast<uint64_t>(e + 1023) << 52);
  const int gap = std::countl_zero(middle) + 1;
  const double lo = Double((gap >= 64 ? 0 : middle << gap) >> 12 | sign |
                           static_cast<uint64_t>(e + 1023 - gap - 52) << 52);
  const double hi_head = Double(Bits(hi) & 0xfffffffff8000000);
  const double hi_tail = hi - hi_head;
  const double c = hi * 0x1.921fb54442d18p0;
  double rest = hi_head * 0x1.921fb5p0 - c;
  rest = Fma(hi_tail, 0x1.921fb5p0, rest);
  rest = Fma(hi_head, 0x1.110b46p-26, rest);
  rest = Fma(hi_tail, 0x1.110b46p-26, rest);
  rest = rest + Fma(hi, 0x1.1a62633145c06p-54, lo * 0x1.921fb54442d18p0);
  const double r = c + rest;
  return {r, (c - r) + rest, quadrant & 3};
}

// The same function with the instructions of FMA3 for __builtin_fma(), which
// is a call into the C library without them.
template <auto function, typename Result, typename... Arguments>
#ifdef __x86_64__
__attribute__((target("fma")))
#endif
Result WithFma3(Arguments... arguments) {
  return function(arguments...);
}
template <bool fma3, auto function, typename Result, typename... Arguments>
constexpr auto Version(Result (*)(Arguments...)) {
  return fma3 ? &WithFma3<function, Result, Arguments...> : function;
}

template <typename T, bool fma3>
constexpr Library MakeLibrary() {
#define VERSION(name) Version<fma3, &T::name>(&T::name)
  Library library = {VERSION(Sin),       VERSION(SinAndCos), VERSION(Tan),
                     VERSION(Atan),      VERSION(Atan2),     VERSION(Hypot),
                     VERSION(SinAndCosf)};
#define OPTIONAL(member, name)            \
  if constexpr (requires { &T::name; }) { \
    library.member = VERSION(name);       \
  }
  OPTIONAL(sinf, Sinf)
  OPTIONAL(cosf, Cosf)
  OPTIONAL(tanf, Tanf)
  OPTIONAL(asinf, Asinf)
  OPTIONAL(acosf, Acosf)
  OPTIONAL(atanf, Atanf)
  OPTIONAL(atan2f, Atan2f)
  OPTIONAL(expf, Expf)
  OPTIONAL(logf, Logf)
  OPTIONAL(powf, Powf)
  OPTIONAL(cbrtf, Cbrtf)
#undef OPTIONAL
#undef VERSION
  return library;
}

// The functions of |T|.
template <typename T>
const Library& LibraryOf() {
#ifdef __x86_64__
  static constexpr Library kWithFma3 = MakeLibrary<T, true>();
  if (mozilla::supports_fma3()) {
    return kWithFma3;
  }
#endif
  static constexpr Library kPlain = MakeLibrary<T, false>();
  return kPlain;
}

}  // namespace ClaimedMath

#endif /* ClaimedMathLibrary_h */
