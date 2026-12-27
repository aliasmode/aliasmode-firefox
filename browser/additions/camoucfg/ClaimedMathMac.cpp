/* -*- Mode: C++; tab-width: 8; indent-tabs-mode: nil; c-basic-offset: 2 -*-
 * vim: set ts=8 sts=2 et sw=2 tw=80:
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

// The functions of the C library of macOS 15 and 26 on an Apple chip.

#include <algorithm>
#include <utility>

#include "ClaimedMathLibrary.h"

namespace ClaimedMath {

namespace {

constexpr double kHalfPi = 0x1.921fb54442d18p+0;
constexpr double kHalfPiRest = 0x1.1a62633145c07p-54;

// clang-format off
constexpr auto kSin = std::to_array<double>({
    0x1.5d8fd1fd19ccdp-33, -0x1.ae5e5a9291f5dp-26, 0x1.71de3567d48a1p-19,
    -0x1.a01a019bfdf03p-13, 0x1.111111110f7dp-7, -0x1.5555555555548p-3,
});
constexpr auto kCos = std::to_array<double>({
    -0x1.8fa49a0861a9bp-37, 0x1.1ee9d7b4e3f05p-29, -0x1.27e4f7eac4bc6p-22,
    0x1.a01a019c844f5p-16, -0x1.6c16c16c14f91p-10, 0x1.555555555554bp-5,
    -0x1p-1,
});
// The bits of 1/pi.
constexpr auto kOneOverPi = std::to_array<uint64_t>({
    0x0000000000000000, 0x517cc1b727220a94, 0xfe13abe8fa9a6ee0,
    0x6db14acc9e21c820, 0xff28b1d5ef5de2b0, 0xdb92371d2126e970,
    0x0324977504e8c90e, 0x7f0ef58e5894d39f, 0x74411afa975da242,
    0x74ce38135a2fbf20, 0x9cc8eb1cc1a99cfa, 0x4e422fc5defc941d,
    0x8ffc4bffef02cc07, 0xf79788c5ad05368f, 0xb69b3f6793e584db,
    0xa7a31fb34f2ff516, 0xba93dd63f5f2f8bd, 0x9e839cfbc5294975,
    0x35fdafd88fc6ae84,
});
constexpr auto kAtan = std::to_array<double>({
    0x1.4a9f5c4724056p-7, -0x1.c0eb85f543412p-6, 0x1.56cdb5d887934p-5,
    -0x1.a38cf590469ecp-5, 0x1.dfe7b9674ae37p-5, -0x1.10f31279ec05dp-4,
    0x1.3b113f18ac049p-4, -0x1.745cf51795b21p-4, 0x1.c71c7096c2725p-4,
    -0x1.2492492179ca3p-3, 0x1.99999999918d8p-3, -0x1.555555555551bp-2,
});
constexpr auto kAtan1 = std::to_array<double>({
    0x1.10f3e20f6a2e2p-8, -0x1.d88d31abc3ae5p-7, 0x1.950e69dcdd967p-7,
    0x1.ff3b7c531aa4ap-8, -0x1.09bc0ab7f914cp-5, 0x1.094966be2b531p-5,
    0x1.a759263f377f2p-7, -0x1.519e110f61b54p-4, 0x1.a1247ca5d9475p-4,
    0x1.5d0b7e9e69054p-6, -0x1.4af2b78215a1bp-2, 0x1.702e05c0b8155p-1,
    0x1.1e00babdefedp-1,
});
constexpr auto kAtan2 = std::to_array<double>({
    0x1.ca7cde5de9bd7p-14, -0x1.265ef51b17db7p-8, 0x1.152311b180e6cp-7,
    -0x1.ac1645739e676p-8, -0x1.91f7e2a7a338fp-8, 0x1.c90e92ac8d86cp-6,
    -0x1.63b543effa4efp-5, 0x1.59bc93f81895ap-6, 0x1.41b15e5e8dcdp-4,
    -0x1.1f6a8499714a2p-2, 0x1.21fb781196ac3p-1, 0x1.700a7c580ea7ep-1,
});
constexpr auto kAtan3 = std::to_array<double>({
    -0x1.883d8959134b3p-12, 0x1.a89224ff69018p-11, -0x1.0120e602f6336p-10,
    0x1.cbd49da316282p-13, 0x1.2fcdacdd6e5b5p-9, -0x1.c0b993a09ce31p-8,
    0x1.73a9328786665p-7, -0x1.2b01fc60cc37ap-7, -0x1.bc317394714b7p-7,
    0x1.3fd2b9f586a67p-4, -0x1.ac97826d5847p-3, 0x1.b1b1b1b1b1b3dp-2,
    0x1.b96e5a78c5c4p-1,
});
constexpr auto kAtan4 = std::to_array<double>({
    0x1.0280537f097f3p-15, 0x1.b4e30d1ba3819p-14, -0x1.e4eef429eb68p-12,
    0x1.25bad4d85cbe1p-10, -0x1.f4ac1342182d2p-10, 0x1.dfaa5e77b7375p-10,
    0x1.13a254d6e5b7cp-9, -0x1.135a0938ec462p-6, 0x1.c963c83985742p-5,
    -0x1.22d719c06115ep-3, 0x1.3b13b13b13b0cp-2, 0x1.f730bd281f69dp-1,
});
constexpr auto kAtan5 = std::to_array<double>({
    0x1.00b6a460ac05dp-14, -0x1.3045b70e93129p-13, 0x1.10f884eac0e0ap-12,
    -0x1.2b9ad13db35a8p-12, -0x1.3182219e21362p-12, 0x1.8cb82a74e0699p-9,
    -0x1.881ec3d15241fp-7, 0x1.2b090aad5f9dcp-5, -0x1.8ad3c44f10dc3p-4,
    0x1.d59ae78c11c49p-3, 0x1.124a85750fb5cp+0,
});
constexpr auto kAtanOfInverse = std::to_array<double>({
    -0x1.83dafda7bd3fdp-7, 0x1.007733e06ceb3p-5, -0x1.81d33e401836dp-5,
    0x1.d78252fa69c1cp-5, -0x1.104146b1a1ae8p-4, 0x1.3afd7a0e6eb75p-4,
    -0x1.745b7f2d72663p-4, 0x1.c71c5edfed48p-4, -0x1.249248e1422e3p-3,
    0x1.999999989ebcap-3, -0x1.5555555554a51p-2,
});
// 2^(i/128)
constexpr auto kPowers = std::to_array<double>({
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
// 128 log2(c) of the 128 parts of [0.7, 1.4) in Powf().
constexpr auto kLogOfPart = std::to_array<double>({
    -0x1.042bd4b9a7c99p+6, -0x1.0014332be0033p+6, -0x1.f804ae8d0cd02p+5,
    -0x1.efec61b011f85p+5, -0x1.e7df5fe538ab3p+5, -0x1.dfdd89d586e2bp+5,
    -0x1.d7e6c0abc3579p+5, -0x1.cffae611ad12bp+5, -0x1.c819dc2d45fe4p+5,
    -0x1.c043859e2fdb3p+5, -0x1.b877c57b1b07p+5, -0x1.b0b67f4f4681p+5,
    -0x1.a8ff971810a5ep+5, -0x1.a152f142981b4p+5, -0x1.99b072a96c6b2p+5,
    -0x1.921800924dd3bp+5, -0x1.8a8980abfbd32p+5, -0x1.8304d90c11fd3p+5,
    -0x1.7b89f02cf2aadp+5, -0x1.7418acebbf18fp+5, -0x1.6cb0f6865c8eap+5,
    -0x1.6552b49986277p+5, -0x1.5dfdcf1eeae0ep+5, -0x1.56b22e6b578e5p+5,
    -0x1.4f6fbb2cec598p+5, -0x1.48365e695d797p+5, -0x1.4106017c3eca3p+5,
    -0x1.39de8e1559f6fp+5, -0x1.32bfee370ee68p+5, -0x1.2baa0c34be1ecp+5,
    -0x1.249cd2b13cd6cp+5, -0x1.1d982c9d52708p+5, -0x1.169c05363f158p+5,
    -0x1.0fa848044b351p+5, -0x1.08bce0d95fa38p+5, -0x1.01d9bbcfa61d4p+5,
    -0x1.f5fd8a9063e35p+4, -0x1.e857d3d361368p+4, -0x1.dac22d3e441d3p+4,
    -0x1.cd3c712d31109p+4, -0x1.bfc67a7fff4ccp+4, -0x1.b2602497d5346p+4,
    -0x1.a5094b54d2828p+4, -0x1.97c1cb13c7ec1p+4, -0x1.8a8980abfbd32p+4,
    -0x1.7d60496cfbb4cp+4, -0x1.7046031c79f85p+4, -0x1.633a8bf437ce1p+4,
    -0x1.563dc29ffacb2p+4, -0x1.494f863b8df35p+4, -0x1.3c6fb650cde51p+4,
    -0x1.2f9e32d5bfdd1p+4, -0x1.22dadc2ab3497p+4, -0x1.162593186da7p+4,
    -0x1.097e38ce60649p+4, -0x1.f9c95dc1d1165p+3, -0x1.e0b1ae8f2fd56p+3,
    -0x1.c7b528b70f1c5p+3, -0x1.aed391ab6674ep+3, -0x1.960caf9abb7cap+3,
    -0x1.7d60496cfbb4cp+3, -0x1.64ce26c067157p+3, -0x1.4c560fe68af88p+3,
    -0x1.33f7cde14cf5ap+3, -0x1.1bb32a600549dp+3, -0x1.0387efbca869ep+3,
    -0x1.d6ebd1f1febfep+2, -0x1.a6f9c377dd31bp+2, -0x1.77394c9d958d5p+2,
    -0x1.47aa07357704fp+2, -0x1.184b8e4c56af8p+2, -0x1.d23afc49139f9p+1,
    -0x1.743ee861f3556p+1, -0x1.16a21e20a0a45p+1, -0x1.72c7ba20f7327p+0,
    -0x1.720d9c06a835fp-1, 0, 0x1.6fe50b6ef0851p+0,
    0x1.6e79685c2d22ap+1, 0x1.11cd1d5133413p+2, 0x1.6bad3758efd87p+2,
    0x1.c4dfab90aab5fp+2, 0x1.0eb389fa29f9bp+3, 0x1.3aa2fdd27f1c3p+3,
    0x1.663f6fac91316p+3, 0x1.918a16e46335bp+3, 0x1.bc84240adabbap+3,
    0x1.e72ec117fa5b2p+3, 0x1.08c588cda79e4p+4, 0x1.1dcd197552b7bp+4,
    0x1.32ae9e278ae1ap+4, 0x1.476a9f983f74dp+4, 0x1.5c01a39fbd688p+4,
    0x1.70742d4ef027fp+4, 0x1.84c2bd02f03b3p+4, 0x1.98edd077e70dfp+4,
    0x1.acf5e2db4ec94p+4, 0x1.c0db6cdd94deep+4, 0x1.d49ee4c32597p+4,
    0x1.e840be74e6a4dp+4, 0x1.fbc16b902680ap+4, 0x1.0790adbb03009p+5,
    0x1.11307dad30b76p+5, 0x1.1ac05b291f07p+5, 0x1.24407ab0e073ap+5,
    0x1.2db10fc4d9aafp+5, 0x1.37124cea4cdedp+5, 0x1.406463b1b0449p+5,
    0x1.49a784bcd1b8bp+5, 0x1.52dbdfc4c96b3p+5, 0x1.5c01a39fbd688p+5,
    0x1.6518fe4677ba7p+5, 0x1.6e221cd9d0cdep+5, 0x1.771d2ba7efb3cp+5,
    0x1.800a563161c54p+5, 0x1.88e9c72e0b226p+5, 0x1.91bba891f1709p+5,
    0x1.9a802391e232fp+5, 0x1.a33760a7f6051p+5, 0x1.abe18797f1f49p+5,
    0x1.b47ebf73882a1p+5, 0x1.bd0f2e9e79031p+5, 0x1.c592fad295b56p+5,
    0x1.ce0a4923a587dp+5, 0x1.d6753e032ea0fp+5, 0x1.ded3fd442364cp+5,
    0x1.e726aa1e754d2p+5, 0x1.ef6d67328e22p+5,
});
// clang-format on

struct Turn {
  double tangent;
  double angle;
  double angle_rest;
};
constexpr auto kTurns = std::to_array<Turn>({
    {0.5, 0x1.dac6705600000p-2, 0x1.bb4f68adfc88cp-38},
    {0.25, 0x1.f5b75f92c0000p-3, 0x1.01bac55b71e7cp-40},
    {0.125, 0x1.fd5ba9aac0000p-4, 0x1.7b6e32c89798ap-43},
});

struct Mac {
  // The sine of r + rest in [-pi/4, pi/4].
  MOZ_ALWAYS_INLINE static double SinPart(double r, double rest) {
    const double x = r + rest;
    const double z = x * x;
    return Fma(x, z * Polynomial(kSin, z), rest) + r;
  }

  // The cosine of a number with the square z.
  MOZ_ALWAYS_INLINE static double CosPart(double z) {
    return Fma(z, Polynomial(kCos, z), 1.0);
  }

  MOZ_ALWAYS_INLINE static double Square(const Reduced& a) {
    const double product = a.r * a.rest;
    return Fma(a.r, a.r, product + product);
  }

  // Up to here three parts of pi/2 are enough.
  static constexpr double kFewTurns = 0x1.000013be57a40p+19;

  MOZ_ALWAYS_INLINE static Reduced ReduceFewTurns(double x) {
    constexpr double kShift = 0x1.8p52;
    const double n = (x * 0x1.45f306dc9c883p-1 + kShift) - kShift;
    const double a = x - n * 0x1.921fb54440000p+0;
    const double b = n * 0x1.68c234c4c0000p-39;
    const double c = n * 0x1.98a2e03707345p-77;
    const double r = a - b;
    return {r, ((a - r) - b) - c, static_cast<int>(n) & 3};
  }

  // |x| 2/pi = n + (-1)^negative m 2^-(shift + 66), and |quadrant| = n
  // modulo 4.
  struct Turns {
    uint64_t m;
    int shift;
    int quadrant;
    bool negative;
  };
  MOZ_ALWAYS_INLINE static Turns ReduceManyTurns(double x) {
    const int exponent = Exponent(x) - 1023;
    const size_t word = static_cast<size_t>(exponent / 64);
    const int bit = exponent % 64;
    const uint64_t f = kSignBit | Bits(x) << 11;
    std::array<uint64_t, 3> w;
    for (size_t i = 0; i < 3; i++) {
      w[i] = kOneOverPi[word + i];
      if (bit) {
        w[i] = w[i] << bit | kOneOverPi[word + i + 1] >> (64 - bit);
      }
    }
    const unsigned __int128 product =
        static_cast<unsigned __int128>(w[1]) * f + Upper(w[2], f);
    uint64_t low = static_cast<uint64_t>(product);
    uint64_t high = static_cast<uint64_t>(product >> 64) + w[0] * f;
    const bool negative = (high >> 61) & 1;
    const int quadrant = static_cast<int>(((high >> 61) + 1) >> 1) & 3;
    if (negative) {
      high = ~high;
      low = ~low;
    }
    high = high << 3 >> 3;
    const int shift = std::countl_zero(high);
    return {high << shift | low >> (64 - shift), shift, quadrant, negative};
  }
  MOZ_ALWAYS_INLINE static uint64_t Upper(uint64_t a, uint64_t b) {
    return static_cast<uint64_t>((static_cast<unsigned __int128>(a) * b) >> 64);
  }
  // pi/4 m, and v 2^-(61 + shift).
  MOZ_ALWAYS_INLINE static uint64_t Angle(const Turns& a) {
    return Upper(0xc90fdaa22168c235, a.m);
  }
  MOZ_ALWAYS_INLINE static double Scaled(uint64_t v, int shift) {
    return Double(Bits(static_cast<double>(v) * 0x1p-61) -
                  (static_cast<uint64_t>(shift) << 52));
  }
  MOZ_ALWAYS_INLINE static double SinOfTurns(const Turns& a) {
    const uint64_t v = Angle(a);
    const double x = Scaled(v, a.shift);
    const double z = x * x;
    return Fma(x, z * Polynomial(kSin, z),
               Scaled(v & 0x0000ffffffffffff, a.shift)) +
           Scaled(v & 0xffff000000000000, a.shift);
  }
  MOZ_ALWAYS_INLINE static double CosOfTurns(const Turns& a) {
    const uint64_t v = Angle(a);
    return CosPart(Scaled(Upper(v, v), 2 * a.shift - 3));
  }

  // __sincos_stret() adds the small part of a small number in a step of its
  // own.
  MOZ_ALWAYS_INLINE static double SinOf(double x, bool with_cosine) {
    const double ax = std::abs(x);
    if (ax <= kHalfPi / 2) {
      return with_cosine ? SinPart(x, 0) : SinPart(0, x);
    }
    if (ax < kFewTurns) {
      const Reduced a = ReduceFewTurns(x);
      return NegateIf(a.quadrant & 2, a.quadrant & 1 ? CosPart(Square(a))
                                                     : SinPart(a.r, a.rest));
    }
    const Turns a = ReduceManyTurns(ax);
    const bool negative = (x < 0) != (a.quadrant >= 2);
    return a.quadrant & 1 ? NegateIf(negative, CosOfTurns(a))
                          : NegateIf(negative != a.negative, SinOfTurns(a));
  }

  MOZ_ALWAYS_INLINE static double Sin(double x) { return SinOf(x, false); }

  MOZ_ALWAYS_INLINE static double Cos(double x) {
    const double ax = std::abs(x);
    if (ax <= kHalfPi / 2) {
      return CosPart(ax * ax);
    }
    if (ax < kFewTurns) {
      const Reduced a = ReduceFewTurns(ax);
      return NegateIf(
          a.quadrant == 1 || a.quadrant == 2,
          a.quadrant & 1 ? SinPart(a.r, a.rest) : CosPart(Square(a)));
    }
    const Turns a = ReduceManyTurns(ax);
    return a.quadrant & 1
               ? NegateIf((a.quadrant == 1) != a.negative, SinOfTurns(a))
               : NegateIf(a.quadrant == 2, CosOfTurns(a));
  }

  MOZ_ALWAYS_INLINE static SineAndCosine<double> SinAndCos(double x) {
    return {SinOf(x, true), Cos(x)};
  }

  MOZ_ALWAYS_INLINE static double Tan(double x) {
    const double ax = std::abs(x);
    double r = x;
    bool inverse = false;
    bool negative = false;
    if (ax >= kFewTurns) {
      const Turns a = ReduceManyTurns(ax);
      r = Scaled(Angle(a), a.shift);
      inverse = a.quadrant & 1;
      negative = ((x < 0) != inverse) != a.negative;
    } else if (ax >= kHalfPi / 2) {
      const Reduced a = ReduceFewTurns(x);
      r = a.r + a.rest;
      inverse = a.quadrant & 1;
      negative = inverse;
    }
    const double z = r * r;
    const double sine = NegateIf(negative, Fma(r, z * Polynomial(kSin, z), r));
    const double cosine = CosPart(z);
    return inverse ? cosine / sine : sine / cosine;
  }

  MOZ_ALWAYS_INLINE static double Atan(double x) {
    const double ax = std::abs(x);
    double angle;
    if (ax >= 0x1p+53) {
      angle = kHalfPi;
    } else if (ax > 2) {
      const double r = 1.0 / ax;
      const double z = r * r;
      angle = (kHalfPiRest - Fma(z * Polynomial(kAtanOfInverse, z), r, r)) +
              kHalfPi;
    } else if (ax > 0x1.aaaaaaaaaaaabp+0) {
      angle = Polynomial(kAtan5, ax - 0x1.d555555461337p+0);
    } else if (ax > 0x1.5555555555555p+0) {
      angle = Polynomial(kAtan4, ax - 0x1.8000000000003p+0);
    } else if (ax > 1) {
      angle = Polynomial(kAtan3, ax - 0x1.2aaaaaaaaaa96p+0);
    } else if (ax > 0.75) {
      angle = Polynomial(kAtan2, ax - 0x1.c0000000f4213p-1);
    } else if (ax > 0.5) {
      angle = Polynomial(kAtan1, ax - 0x1.4000000000027p-1);
    } else if (ax > 0x1.d12ed0af1a27fp-27) {
      const double z = ax * ax;
      angle = Fma(z * Polynomial(kAtan, z), ax, ax);
    } else {
      angle = ax;
    }
    return NegateIf(x < 0, angle);
  }

  MOZ_ALWAYS_INLINE static double Atan2(double y, double x) {
    double sign = y < 0 ? -1.0 : 1.0;
    // The angle so far is a + a_rest.
    double a = 0;
    double a_rest = 0;
    double over = std::abs(y);
    double under = std::abs(x);
    if (x < 0) {
      a = Fma(sign, 0x1.921fb54440000p+1, a);
      a_rest = Fma(sign, 0x1.68c234c4c6629p-38, a_rest);
      sign = -sign;
    }
    if (over == under) {
      a = Fma(sign, 0x1.921fb54440000p-1, a);
      a_rest = Fma(sign, 0x1.68c234c4c6629p-40, a_rest);
      return a_rest + a;
    }
    if (under < over) {
      a = Fma(sign, 0x1.921fb54440000p+0, a);
      a_rest = Fma(sign, 0x1.68c234c4c6629p-39, a_rest);
      sign = -sign;
      std::swap(over, under);
    }
    // Turn by the angles with the tangents 1/2, 1/4 and 1/8.
    double under_rest = 0;
    for (const Turn& turn : kTurns) {
      if (over < under * turn.tangent) {
        continue;
      }
      const double sum = Fma(over, turn.tangent, under);
      under_rest = under_rest + Fma(over, turn.tangent, under - sum);
      over = Fma(under, -turn.tangent, over);
      under = sum;
      a = Fma(sign, turn.angle, a);
      a_rest = Fma(sign, turn.angle_rest, a_rest);
    }
    const int gap = Exponent(under) - Exponent(over);
    over = sign * over;
    const double q = over / under;
    if (gap > 30) {
      if (gap > 60 && a != 0) {
        return a_rest + a;
      }
      const double tiny = q * 0x1p+128;
      if (tiny != 0) {
        a_rest = Fma(Fma(tiny, -0x1p-64, tiny), 0x1p-128, a_rest);
      }
      return a_rest + a;
    }
    const double z = q * q;
    const double q_rest = Fma(-under_rest, q, Fma(-q, under, over)) / under;
    const double t = z * -0x1.555555555548fp-2;
    const double c = t + 1.0;
    const double c_rest = (t + (1.0 - c)) + -0x1.027f9f7e28f03p-59;
    const double m = q * c;
    const double m_rest = Fma(q_rest, c, Fma(q, c_rest, Fma(q, c, -m)));
    const double p =
        q * 0x1.2c93f48b79173p-4 *
        (Fma(z + 0x1.b594d97787601p-1, z, 0x1.9e459e5bf3b17p+0) * z) *
        (Fma(z + -0x1.0bd56e27c9fd4p+1, z, 0x1.af261ae1512b6p+0) * z);
    const double sum = a + m;
    return sum + ((m + (a - sum)) + ((a_rest + p) + m_rest));
  }

  MOZ_ALWAYS_INLINE static double Hypot(double x, double y) {
    const double a = std::max(std::abs(x), std::abs(y));
    double b = std::min(std::abs(x), std::abs(y));
    if (Exponent(a) - Exponent(b) > 27) {
      b = 0;
    }
    return std::sqrt(Fma(b, b, a * a));
  }

  // The sine and the cosine of r in [-pi/4, pi/4], good enough for a float.
  MOZ_ALWAYS_INLINE static double ShortSin(double r) {
    const double z = r * r;
    const double cube = r * z;
    return Fma(z * cube, Fma(z, -0x1.9943e0fc4818fp-13, 0x1.11073afd145ebp-7),
               Fma(cube, -0x1.555545268a02ap-3, r));
  }
  MOZ_ALWAYS_INLINE static double ShortCos(double r) {
    const double z = r * r;
    return Fma(z,
               Fma(z * z, Fma(z, 0x1.99169fc938f4ap-16, -0x1.6c07f16945df4p-10),
                   Fma(z, 0x1.55553c7899699p-5, -0x1.ffffffcb82e97p-2)),
               1.0);
  }
  // sin(r + n pi/2)
  MOZ_ALWAYS_INLINE static float ShortSin(double r, int n) {
    return static_cast<float>(
        NegateIf(n & 2, n & 1 ? ShortCos(r) : ShortSin(r)));
  }

  // 2/pi modulo 2^power, more or less than zero. The first of the two parts
  // has 29 bits.
  struct Parts {
    double head;
    double tail;
  };
  MOZ_ALWAYS_INLINE static Parts RestOfTwoOverPi(int power) {
    const size_t lowest = static_cast<size_t>(1074 + power);
    const size_t at = lowest / 8;
    const size_t bit = lowest % 8;
    unsigned __int128 bits =
        static_cast<unsigned __int128>(EightBytesOfTwoOverPi(at + 8)) << 64 |
        EightBytesOfTwoOverPi(at);
    if (bit) {
      bits = bits >> bit | static_cast<unsigned __int128>(kTwoOverPi[at + 16])
                               << (128 - bit);
    }
    const int64_t high = static_cast<int64_t>(bits >> 64);
    const double head = Double((Bits(static_cast<double>(high)) + 0x800000) &
                               0xffffffffff000000);
    const double tail =
        static_cast<double>(high - static_cast<int64_t>(head)) * 0x1p+64 +
        static_cast<double>(static_cast<uint64_t>(bits));
    return {std::ldexp(head, power - 64), std::ldexp(tail, power - 128)};
  }

  // How many first bits of 2/pi are left out for x: they only change n by an
  // even number.
  MOZ_ALWAYS_INLINE static int DroppedBits(double x) {
    return std::max(((Exponent(x) - 896) & ~1) - 150, 0);
  }

  // x = (n + r) pi/2 |unit| for a large number that a float holds, and |odd| is
  // whether n is.
  struct Part {
    double r;
    bool odd;
  };
  MOZ_ALWAYS_INLINE static Part LargePart(double x, int unit, double add) {
    const Parts parts = RestOfTwoOverPi(unit - DroppedBits(x));
    const double turns = x * (parts.head / unit) + add;
    const double n = std::nearbyint(turns);
    return {(turns - n) + x * (parts.tail / unit),
            (static_cast<int>(n) & 1) != 0};
  }
  // sin(x + pi |add|)
  MOZ_ALWAYS_INLINE static float SinOfLarge(double x, double add) {
    const Part part = LargePart(x, 2, add);
    const double z = part.r * part.r;
    const double p = NegateIf(part.odd, part.r) *
                     Fma(z, z + -0x1.0a8b9fc97b22cp+2, 0x1.ef88f0b1250c1p+3);
    const double q = 0x1.39502de83d49cp-4 *
                     Fma(z, z + -0x1.d31f4a0a55230p+1, 0x1.537b6744fa779p+1);
    return static_cast<float>(p * q);
  }

  MOZ_ALWAYS_INLINE static float Sinf(float x) {
    const double y = x;
    const float ax = std::abs(x);
    if (ax >= 120) {
      return SinOfLarge(y, 0);
    }
    if (ax >= 0x1.921fb6p-1f) {
      const double n = std::nearbyint(y * 0x1.45f306dc9c883p-1);
      return ShortSin(Fma(-n, kHalfPi, y), static_cast<int>(n));
    }
    return ax < 0x1p-12f ? x : static_cast<float>(ShortSin(y));
  }

  MOZ_ALWAYS_INLINE static float Cosf(float x) {
    const double y = std::abs(x);
    if (y >= 0x1p+26) {
      return SinOfLarge(y, 0.5);
    }
    if (y >= 0x1.921fb6p-1) {
      const double n = std::nearbyint(y * 0x1.45f306dc9c883p-1);
      double r = Fma(-n, kHalfPi, y);
      if (y >= 120) {
        r = Fma(-n, kHalfPiRest, r);
      }
      return ShortSin(r, static_cast<int>(n) + 1);
    }
    return y < 0x1p-12 ? 1 : static_cast<float>(ShortCos(y));
  }

  // A compiler for macOS makes one call of sin(x) and cos(x), to a function
  // that rounds another way than each of them.
  MOZ_ALWAYS_INLINE static SineAndCosine<float> SinAndCosf(float x) {
    if (std::abs(x) < 0x1p-12f) {
      return {x, 1};
    }
    Parts parts = {0x1.45f306dc9c883p-1, 0};
    if (std::abs(x) >= 120) {
      parts = RestOfTwoOverPi(2 - DroppedBits(x));
    }
    const double turns = x * parts.head;
    const double n = std::nearbyint(turns);
    const double r = (turns - n) + x * parts.tail;
    const double z = r * r;
    const double sine =
        r * 0x1.4bc899499342cp-13 *
        Fma(z, z + -0x1.c3d3ee4f8713fp+3, 0x1.44921a30f0d80p+5) *
        Fma(z, z + -0x1.ef09ab49e3a5bp+3, 0x1.e97264e36bd93p+7);
    const double cosine =
        0x1.d9c364e9721d5p-11 *
        Fma(z, z + -0x1.0bc0396540c13p+3, 0x1.d78212789bc11p+2) *
        Fma(z, z + -0x1.d6f5ade6c8c37p+3, 0x1.2c6b9c7f88fa0p+7);
    const int64_t quadrant = static_cast<int64_t>(n);
    const float s = static_cast<float>(NegateIf(quadrant & 2, sine));
    const float c = static_cast<float>(NegateIf(quadrant & 2, cosine));
    return quadrant & 1 ? SineAndCosine<float>{c, -s}
                        : SineAndCosine<float>{s, c};
  }

  MOZ_ALWAYS_INLINE static float Tanf(float x) {
    const double y = x;
    if (std::abs(x) < 0x1.921fb6p-1f) {
      if (std::abs(x) < 0x1p-12f) {
        return x;
      }
      const double z = y * y;
      const double z2 = z * z;
      const double high =
          Fma(z2, 0x1.fe5da804efbdcp-9,
              Fma(z, 0x1.1e9c887f6c8a1p-10, 0x1.487da95c9f173p-7));
      const double middle = Fma(z, 0x1.61eb51f86747cp-6, 0x1.ba586a7f44ae7p-5);
      const double low =
          Fma(z2, middle, Fma(z, 0x1.1110746e09b07p-3, 0x1.555555d8d8930p-2));
      return static_cast<float>(Fma(y, z * Fma(z2 * z2, high, low), y));
    }
    Part part;
    if (std::abs(x) < 0x1p+26f) {
      const double turns = y * 0x1.45f306ep-1;
      const double n = std::nearbyint(turns);
      part = {Fma(y, -0x1.b1bbead603d8bp-32, turns - n),
              (static_cast<int>(n) & 1) != 0};
    } else {
      part = LargePart(y, 1, 0);
    }
    const double z = part.r * part.r;
    const double p = part.r *
                     Fma(z, 0x1.51d4a014005d8p+2, 0x1.e91f74c2eeaabp+1) *
                     Fma(z, z + -0x1.609394a49adf1p-2, 0x1.81ba4203c502dp-1);
    const double q = Fma(z, z + -0x1.88f856cde0b64p+0, 0x1.db0d5be6b368bp-1) *
                     Fma(z, z + 0x1.d3764811481d2p-1, 0x1.2d17a5cc6b70bp-1);
    return static_cast<float>(part.odd ? -1.0 / (p * q) : p * q);
  }

  MOZ_ALWAYS_INLINE static double SmallAsin(double x) {
    const double z = x * x;
    const double high = Fma(z, 0x1.15e1a450e8b98p-5, 0x1.169f766637e01p-6);
    const double middle = Fma(z, 0x1.fe10bae9583bap-6, 0x1.6d55e6da5eec2p-5);
    const double low = Fma(z, 0x1.3334481d0bc2fp-4, 0x1.555554d58f2f9p-3);
    const double z2 = z * z;
    return Fma(x, z * Fma(z2, Fma(z2, high, middle), low), x);
  }
  // acos(1 - y) / sqrt(y)
  MOZ_ALWAYS_INLINE static double AcosPart(double y) {
    const double high = Fma(y, 0x1.ee93cb2957053p-10, 0x1.140186da86810p-9);
    const double middle = Fma(y, 0x1.07e5fa0a35d8bp-7, 0x1.b21ec14e82132p-6);
    const double low = Fma(y, 0x1.e2b8cc3173f9ep-4, 0x1.6a09e64c7c6e1p+0);
    const double y2 = y * y;
    return Fma(y2, Fma(y2, high, middle), low);
  }

  MOZ_ALWAYS_INLINE static float Asinf(float x) {
    const float ax = std::abs(x);
    if (ax < 0x1p-27f) {
      return x;
    }
    if (ax <= 0.5f) {
      return static_cast<float>(SmallAsin(x));
    }
    if (ax == 1.0f) {
      return std::copysign(0x1.921fb4p+0f, x);
    }
    const double y = 1.0f - ax;
    return std::copysign(
        static_cast<float>(Fma(-AcosPart(y), std::sqrt(y), kHalfPi)), x);
  }

  MOZ_ALWAYS_INLINE static float Acosf(float x) {
    const float ax = std::abs(x);
    if (ax < 0x1p-9f) {
      return static_cast<float>(kHalfPi - x);
    }
    if (ax <= 0.5f) {
      return static_cast<float>(kHalfPi - SmallAsin(x));
    }
    if (ax == 1.0f) {
      return x > 0 ? 0.0f : 0x1.921fb4p+1f;
    }
    const double y = 1.0f - ax;
    const double part = AcosPart(y);
    const double root = std::sqrt(y);
    return static_cast<float>(x > 0 ? part * root
                                    : Fma(-part, root, 2 * kHalfPi));
  }

  // The four factors of atan(x) / x with the squares z of x.
  MOZ_ALWAYS_INLINE static std::array<double, 4> AtanFactors(double z) {
    return {Fma(z, z + 0x1.2609372076e2cp+1, 0x1.38f4c070b63c1p+1),
            Fma(z, z + 0x1.53db49b9fcf6bp-6, 0x1.e4fa479729042p+1),
            Fma(z, z + -0x1.792d5bf17c0bcp+1, 0x1.5e43168d7c2b6p+2),
            Fma(z, z + -0x1.3e370146726b3p+2, 0x1.ae0fb08f2dc00p+2)};
  }
  static constexpr double kAtanFactor = 0x1.80bc0fe23203dp-9;

  MOZ_ALWAYS_INLINE static float Atanf(float x) {
    const float ax = std::abs(x);
    if (ax < 0x1p-27f) {
      return x;
    }
    if (ax >= 0x1.c3c4e6p+22f) {
      return std::copysign(0x1.921fb4p+0f, x);
    }
    if (ax <= 1.0f) {
      const double y = x;
      const std::array<double, 4> f = AtanFactors(y * y);
      return static_cast<float>(y * kAtanFactor *
                                ((f[0] * f[1]) * (f[2] * f[3])));
    }
    const double y = ax;
    const double r = 1.0 / y;
    const double z = y * y;
    const double a = Fma(z, z + 0x1.d6b74d6295266p-1, 0x1.98dc25f02f8e9p-2);
    const double b = Fma(z, z + -0x1.5505d3cf68fb0p-8, 0x1.022d8b8d718a9p-2);
    const double c = Fma(z, z + -0x1.0dfcb5ed76ca4p-1, 0x1.626645186b1cep-3);
    const double d = Fma(z, z + -0x1.70baa17f25493p-1, 0x1.207f5efa5231dp-3);
    double r16 = r * r;
    r16 *= r16;
    r16 *= r16;
    r16 *= r16;
    return std::copysign(
        static_cast<float>(Fma(-(r * ((a * b) * (c * d))), r16, kHalfPi)), x);
  }

  MOZ_ALWAYS_INLINE static double AtanOfQuotient(double q) {
    const std::array<double, 4> f = AtanFactors(q * q);
    return f[0] * f[1] * kAtanFactor * (f[2] * f[3] * q);
  }

  MOZ_ALWAYS_INLINE static float Atan2f(float y, float x) {
    const double over = y;
    const double under = x;
    double angle;
    if (std::abs(y) == std::abs(x)) {
      angle = std::copysign(x > 0 ? kHalfPi / 2 : 1.5 * kHalfPi, y);
    } else if (std::abs(y) > std::abs(x)) {
      angle = std::copysign(kHalfPi, y) - AtanOfQuotient(under / over);
    } else {
      const double q = over / under;
      if (x > 0) {
        angle = AtanOfQuotient(q);
      } else if (std::abs(q) < 0x1p-22) {
        return std::copysign(0x1.921fb4p+1f, y);
      } else {
        angle = AtanOfQuotient(q) + std::copysign(2 * kHalfPi, y);
      }
    }
    return static_cast<float>(angle);
  }

  // 2^((n + rest) / 128)
  MOZ_ALWAYS_INLINE static float Power(int n, double rest) {
    const double scale = Double(Bits(kPowers[static_cast<size_t>(n & 127)]) +
                                (static_cast<uint64_t>(n >> 7) << 52));
    return static_cast<float>(
        Fma(Fma(0x1.ebfbdff30d656p-17, rest, 0x1.62e4453e10daep-8) * rest,
            scale, scale));
  }

  MOZ_ALWAYS_INLINE static float Expf(float x) {
    constexpr double kSteps = 0x1.71547652b82fep+7;
    constexpr double kShift = 0x1.8p52;
    const double n = Fma(kSteps, double{x}, kShift) - kShift;
    return Power(static_cast<int>(n), Fma(kSteps, double{x}, -n));
  }

  MOZ_ALWAYS_INLINE static float Powf(float x, float y) {
    const uint32_t bits = std::bit_cast<uint32_t>(x);
    const uint32_t offset = bits - 0x3f338000;
    const uint32_t i = offset >> 16 & 127;
    const uint32_t exponent = offset & 0xff800000;
    const double z = std::bit_cast<float>(bits - exponent);
    // log2(x), in steps of 1/128.
    const double c = i < 76 ? (180 + i) / 256.0 : (52 + i) / 128.0;
    const double r = Fma(z, 1.0 / c, -1.0);
    const double steps = (static_cast<int32_t>(exponent) >> 16) + kLogOfPart[i];
    const double tail =
        Fma(Fma(r, -0x1.71559dca827ebp+5, 0x1.ec71c53b3b1e8p+5), r * r,
            Fma(r, -0x1.715476529654cp+6, 0x1.71547652aef42p+7));
    const double power = y * Fma(tail, r, steps);
    const double n = std::round(power);
    return Power(static_cast<int>(n), power - n);
  }
};

}  // namespace

const Library& MacLibrary() { return LibraryOf<Mac>(); }

}  // namespace ClaimedMath
