/* -*- Mode: C++; tab-width: 8; indent-tabs-mode: nil; c-basic-offset: 2 -*-
 * vim: set ts=8 sts=2 et sw=2 tw=80:
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

/*
 * glibc's pow is Szabolcs Nagy's from Arm's optimized-routines (math/pow.c,
 * Copyright (c) 2018-2020 Arm Limited, SPDX-License-Identifier: MIT OR
 * Apache-2.0 WITH LLVM-exception), as UcrtMathPow.c, but with 128 steps in the
 * exponential, which are every second one of the Windows CRT's 256, and with a
 * fused multiply-add wherever the compiler can make one.
 *
 * Apple's has a logarithm to base 2 around 129 points and an exponential with
 * 128 steps.
 *
 * Each FMA() is one rounding and every other operation has its own, in this
 * order, so this must be built without FP contraction. Results were compared
 * with the real libraries on 10 million powers each
 * (browser/tests/playwright/patches/identity-pow.py has some of them).
 */

#include "builtin/IdentityPow.h"

#include <stdint.h>
#include <string.h>

#include <cmath>
#include <limits>

#include "builtin/UcrtMathPowTables.h"
#include "mozilla/Attributes.h"
#include "mozilla/SSE.h"

/* GCC ignores this pragma (and warns); -ffp-contract=off covers it there. */
#ifdef __clang__
#pragma STDC FP_CONTRACT OFF
#endif

#define FMA(a, b, c) __builtin_fma(a, b, c)

namespace {

constexpr uint64_t kSign = 0x8000000000000000ULL;
constexpr uint64_t kOne = 0x3ff0000000000000ULL;
constexpr uint64_t kExponent = 0xfff0000000000000ULL;
constexpr double kInfinity = std::numeric_limits<double>::infinity();

MOZ_ALWAYS_INLINE double D(uint64_t b) {
  double x;
  memcpy(&x, &b, sizeof x);
  return x;
}

MOZ_ALWAYS_INLINE uint64_t B(double x) {
  uint64_t b;
  memcpy(&b, &x, sizeof b);
  return b;
}

/* |x|^y with the sign of |negative|. ix is x's bits, a subnormal normalized
   with its exponent going negative; x is not 1 and 2^-65 <= |y| < 2^63. */
struct Glibc {
  static MOZ_ALWAYS_INLINE double Power(uint64_t ix, double y, bool negative) {
    /* log(x) = hi + lo */
    const uint64_t tmp = ix - 0x3fe6955500000000ULL;
    const int i = int((tmp >> 45) & 127);
    const double k = double(int64_t(tmp) >> 52);
    const double z = D(ix - (tmp & kExponent));
    const double r = FMA(D(POW_LOG_INVC[i]), z, -1.0);
    const double t1 = FMA(k, D(LN2HI), D(POW_LOG_LOGC[i]));
    const double t2 = t1 + r;
    const double lo1 = FMA(k, D(LN2LO), D(POW_LOG_LOGCTAIL[i]));
    const double lo2 = t1 - t2 + r;
    const double ar = -0.5 * r;
    const double ar2 = r * ar;
    const double ar3 = r * ar2;
    const double head = t2 + ar2;
    const double lo3 = FMA(ar, r, -ar2);
    const double lo4 = t2 - head + ar2;
    const double p = FMA(
        ar2,
        FMA(ar2, FMA(r, -0x1.0002b8b263fc3p-3 * -8, 0x1.2495b9b4845e9p-3 * -8),
            FMA(r, -0x1.555555529a47ap-3 * 4, 0x1.999999959554ep-3 * 4)),
        FMA(r, -0x1.0000000000006p-2 * -2, 0x1.555555555556p-2 * -2));
    const double rest = FMA(ar3, p, (lo3 + (lo1 + lo2)) + lo4);
    const double hi = head + rest;
    const double lo = head - hi + rest;

    /* exp(y log(x)) */
    const double ehi = y * hi;
    const double elo = FMA(y, lo, FMA(y, hi, -ehi));
    const uint32_t exponent = uint32_t(B(ehi) >> 52) & 0x7ff;
    if (exponent < 0x3c9) {
      return negative ? -(1.0 + ehi) : 1.0 + ehi;
    }
    if (exponent >= 0x409) {
      const double limit = ehi < 0 ? 0.0 : kInfinity;
      return negative ? -limit : limit;
    }
    const uint64_t ki = B(FMA(ehi, 0x1.71547652b82fep7, 0x1.8p52));
    const double kd = double(int32_t(ki));
    double e = FMA(kd, -0x1.62e42fefa0000p-8, ehi);
    e = FMA(kd, -0x1.cf79abc9e3b39p-47, e);
    e = e + elo;
    const int j = 4 * int(ki & 127);
    uint64_t sbits = EXP_TAB[j + 1] + (ki << 45) + (negative ? kSign : 0);
    const double e2 = e * e;
    const double q =
        FMA(e2 * e2, FMA(e, 0x1.1111167a4d017p-7, 0x1.55555cf172b91p-5),
            FMA(e2, FMA(e, 0x1.555555555543cp-3, 0x1.ffffffffffdbdp-2),
                D(EXP_TAB[j]) + e));
    if (exponent < 0x408) {
      return FMA(D(sbits), q, D(sbits));
    }

    /* The result may overflow or be subnormal; sbits' exponent may have
       wrapped. */
    if (!(ki & 0x80000000)) {
      const double scale = D(sbits - (1009ULL << 52));
      return 0x1p1009 * FMA(q, scale, scale);
    }
    sbits += 1022ULL << 52;
    const double scale = D(sbits);
    const double sq = scale * q;
    double result = scale + sq;
    if (std::fabs(result) < 1.0) {
      /* Round once into the subnormal range. */
      const double one = result < 0.0 ? -1.0 : 1.0;
      double low = scale - result + sq;
      const double high = one + result;
      low = one - high + result + low;
      result = (high + low) - one;
      if (result == 0.0) {
        result = D(sbits & kSign);
      }
    }
    return 0x1p-1022 * result;
  }
};

/* For c = 1 + i/128 or a number close to it: the upper halves of the rest of
   log2(c) and of 1/c, and log2(c) rounded. */
constexpr uint64_t kAppleLog[258] = {
    0x000000003ff00000, 0x0000000000000000, 0xbc0ebef93fefc068,
    0x3f8706adaf949f49, 0x3bab0b5d3fef81a8, 0x3f96f6435f8f3269,
    0x3c2ec7643fef445d, 0x3fa11d9d6edefdb8, 0x3bbbc33d3fef0871,
    0x3fa6aa8c69f82995, 0x3b8261bf3feecc32, 0x3fac4a04287d6529,
    0xbb6669b23fee920f, 0x3fb0e0c68e424ace, 0xbc0ca7313fee56ee,
    0x3fb3add69167a803, 0xbc20d8513fee1e52, 0x3fb6617ac26d3c85,
    0xbbc630d63fede50f, 0x3fb92246d1c79540, 0x3b74d1953fedad92,
    0x3fbbd24b77dbb164, 0x3c043bb83fed7712, 0x3fbe7af7c8933e03,
    0x3c6e54c13fed411b, 0x3fc090e9025eddd4, 0x3c1ef8a03fed0cfe,
    0x3fc1db051c140737, 0xbc117e843fecd75d, 0x3fc33127811d49f6,
    0xbc15ffe33feca3c2, 0x3fc47cbbf2792a04, 0x3bf265a13fec72bb,
    0x3fc5b9eaf8e6028b, 0x3c423d8f3fec404b, 0x3fc70275f1837cd6,
    0x3c438f233fec0df8, 0x3fc84c8ea3631e5b, 0x3bca3acf3febdc79,
    0x3fc9937c528da973, 0xbb9531f63febac9a, 0x3fcad1d89ecd0361,
    0x3c6563203feb7d57, 0x3fcc0e457f1a4606, 0xbc0c163d3feb4e23,
    0x3fcd4c6ec7f0fa9b, 0xbbba40e13feb2043, 0x3fce83b51de1e130,
    0xbbc7e2273feaf2f4, 0x3fcfb929fcb47417, 0xbc1c14b63feac4f8,
    0x3fd07aa91b2ca230, 0x3bd5ff933fea985d, 0x3fd1150405368efc,
    0x3c1cf38b3fea6c72, 0x3fd1adfba4172d24, 0x3c054efc3fea41fc,
    0x3fd242d294235c3a, 0xbba4d3ba3fea1613, 0x3fd2ddbbfb7f3c85,
    0xbc5100723fe9ec65, 0x3fd371b8e9222827, 0xbc7cd2013fe9c1f1,
    0x3fd4096a3fa76078, 0x3bdf75713fe999e1, 0x3fd49976c7cfb747,
    0xbc041a1c3fe971c7, 0x3fd52a89b6126155, 0xbbd3ca043fe9495a,
    0x3fd5bdb10e1494ce, 0x3c039bdd3fe92122, 0x3fd65101a7359962,
    0x3b93fcad3fe8fa0a, 0x3fd6e11602431b0e, 0x3c3c1b243fe8d2f8,
    0x3fd771f64145b29f, 0x3c2f706a3fe8ada3, 0x3fd7fd3a0cd1729b,
    0x3bd918b83fe887a8, 0x3fd88bc1f2b8fde1, 0xbc2608613fe861f5,
    0x3fd91a168bad4093, 0xbbfe1d823fe83bac, 0x3fd9ab83601c2e99,
    0xbc2aee253fe81812, 0x3fda338d65098fbf, 0x3c1a69003fe7f4e7,
    0x3fdabab52f19a9cb, 0xbc0f037e3fe7d08a, 0x3fdb47463d06a5f0,
    0x3c2340b73fe7adab, 0x3fdbcedccd4da020, 0xbbed72fc3fe78ac8,
    0x3fdc574b4f99ab6d, 0xbc2e1aae3fe7674e, 0x3fdce2d8491411da,
    0xbc5131033fe74516, 0x3fdd6a3ba17a98be, 0xbc118bbe3fe7237e,
    0x3fddefe824a6fe07, 0x3c2e68a13fe701f8, 0x3fde760f0bc2be8b,
    0x3c3ea09e3fe6e2c1, 0x3fdef3a91e17bbc9, 0xbc6f56bb3fe6c240,
    0x3fdf77299fcad5de, 0x3c4a86963fe6a196, 0x3fdffc0dbd620500,
    0xbc25c2883fe6810c, 0x3fe04097743d5c6f, 0x3c7fac703fe66156,
    0x3fe081d335d14e25, 0x3c33a9f83fe6421b, 0x3fe0c26c86b500df,
    0x3c6397df3fe6239f, 0x3fe101d26a8d3ec4, 0x3c4eed683fe6057d,
    0x3fe140d32757ef1b, 0xbbdc85393fe5e6c8, 0x3fe181602d908fc1,
    0x3c257ab03fe5c88f, 0x3fe1c1412597d32d, 0x3bc639043fe5ac59,
    0x3fe1fd31c7e401e5, 0x3c5c090a3fe58e2f, 0x3fe23d9f51b99eb2,
    0x3c167a3e3fe572b0, 0x3fe278a8c472c40f, 0xbbf2e2123fe5552c,
    0xbfda8f468bea6bab, 0x3c50b09f3fe538c4, 0xbfda1401a35e2207,
    0x3c3d724e3fe51da3, 0xbfd99dad548d5854, 0x3bdb2df33fe5014f,
    0xbfd9217b478247c6, 0x3c7dc05c3fe4e5f6, 0xbfd8a8f65b8148dc,
    0xbc6280263fe4cb44, 0xbfd832b8e69895b4, 0xbc42ec4d3fe4af97,
    0xbfd7b78304d09278, 0x3be07f8f3fe494df, 0xbfd73ff3131de57a,
    0x3c5aa8043fe47a6e, 0xbfd6c907a7936f76, 0xbc23a9d13fe46037,
    0xbfd6528920cd0775, 0x3c157e153fe44758, 0xbfd5e190433aef0e,
    0xbc1c5e8c3fe42d10, 0xbfd56998ac049478, 0xbc26d1ef3fe414a2,
    0xbfd4f9884d6cfb2f, 0x3c57b5cf3fe3faa2, 0xbfd481adba3bc479,
    0x3c4c44373fe3e1a4, 0xbfd40de517e6879c, 0xbc702b7b3fe3c990,
    0xbfd39dce8d0c6f05, 0x3c7803ce3fe3b1bb, 0xbfd32e56a8c00a1e,
    0xbc76ff603fe398b0, 0xbfd2b8a31c011109, 0x3bd74b4a3fe380a5,
    0xbfd24714e481adf7, 0x3bd6010c3fe36a2c, 0xbfd1dc7279db548f,
    0x3c48b8973fe351dc, 0xbfd16889c7153834, 0xbc2a84b23fe339e9,
    0xbfd0f5cd7fa7752c, 0xbbd88c373fe323ac, 0xbfd08ac35435c943,
    0xbbc6fbf93fe30c53, 0xbfd019dc059d0e54, 0x3bf111ca3fe2f6db,
    0xbfcf6320a3e9eb20, 0xbbfb7cc43fe2e05b, 0xbfce87862d120f6b,
    0xbbc4f1023fe2ca3a, 0xbfcdae8b05ec1659, 0x3c056e0a3fe2b461,
    0xbfccd75698d83d8e, 0x3bf96f3e3fe29f22, 0xbfcc051d7f25d8c7,
    0xbbec0f453fe28808, 0xbfcb1f77901c26d4, 0xbbf3bc703fe27389,
    0xbfca52c7fa334e41, 0xbbbf1f003fe25d32, 0xbfc972ab200ae538,
    0xbc6a2c6d3fe249c6, 0xbfc8aef62d76aa72, 0x3c41beab3fe233c6,
    0xbfc7d04afe225801, 0xbc54f6153fe21f57, 0xbfc70088de1f5b2d,
    0x3c290e853fe20b41, 0xbfc6336ad8a92825, 0xbba6ad5e3fe1f655,
    0xbfc55cd01eaa9487, 0x3bc5753a3fe1e203, 0xbfc48b713902f7fe,
    0xbbdbbf393fe1ce6e, 0xbfc3c0cc1d1b1692, 0xbb8ae1d33fe1bb6e,
    0xbfc2fb577a193876, 0xbbd4d76f3fe1a8ac, 0xbfc2379731e9df8f,
    0x3c0bb1b03fe194f0, 0xbfc168c50866af19, 0x3c3a48a53fe18154,
    0xbfc09a5bcb833e9e, 0x3ba5a0983fe16ed7, 0xbfbfadd6b7f005b1,
    0x3c0b41903fe15b12, 0xbfbe0a139ddec9d0, 0xbc4080e43fe14803,
    0xbfbc73a3428818bc, 0x3bc9b8cb3fe1358a, 0xbfbae8051978c11b,
    0xbc2d8b833fe12303, 0xbfb9598fa7feff2b, 0xbba7a1293fe11141,
    0xbfb7da11dd576bbe, 0xbbe388f73fe0fe07, 0xbfb63919388d8212,
    0x3bedc80c3fe0ed3a, 0xbfb4cb396209a15a, 0x3c597adf3fe0da57,
    0xbfb32e39f0a97dd1, 0x3bfa2e1c3fe0ca09, 0xbfb1c83bbb91b133,
    0x3b44b8943fe0b80b, 0xbfb03b9bf822af8e, 0x3bc4ae6c3fe0a76c,
    0xbfad977378a15b0c, 0xbc473d493fe095dd, 0xbfaa8b0f9d7eed2f,
    0x3bfc4c603fe084a8, 0xbfa78b28a5f18eb0, 0xbbc08d1e3fe07294,
    0xbfa461023c6c2b3f, 0x3b9e5abc3fe062fa, 0xbfa1a30ab127d27f,
    0xbbf9605e3fe05187, 0xbf9d1dafa56778af, 0x3bcf176c3fe04027,
    0xbf96f5700660f22d, 0x3c1200bd3fe02fe4, 0xbf912c35b1e2912e,
    0xbc1b6a1c3fe01f94, 0xbf86b1027d8347ea, 0x3b806a723fe00f11,
    0xbf75b2440dc383d5, 0x000000003fe00000, 0x0000000000000000,
};

/* 2^(k/128) and the rest of it. */
constexpr uint64_t kAppleExp[256] = {
    0x3ff0000000000000, 0x0000000000000000, 0x3ff0163da9fb3335,
    0xbd13a4bc88ab6f0b, 0x3ff02c9a3e778061, 0x3ce91137d36a5dac,
    0x3ff04315e86e7f85, 0x3d079d9482b6e550, 0x3ff059b0d3158574,
    0xbd04ca556a1b2fa8, 0x3ff0706b29ddf6de, 0x3d040ee9a808de1d,
    0x3ff0874518759bc8, 0xbcd87a10f84f53b7, 0x3ff09e3ecac6f383,
    0xbd0801b99f4f5b18, 0x3ff0b5586cf9890f, 0xbd1106d9ba253401,
    0x3ff0cc922b7247f7, 0xbd06269675ff4e35, 0x3ff0e3ec32d3d1a2,
    0xbcb62d2d983e6844, 0x3ff0fb66affed31b, 0x3ce2c399e6b423b5,
    0x3ff11301d0125b51, 0x3d0ec8769e7386f7, 0x3ff12abdc06c31cc,
    0x3cc7cf4b389b60d3, 0x3ff1429aaea92de0, 0x3d09a8cab70c1007,
    0x3ff15a98c8a58e51, 0xbcf846f8d141b1d0, 0x3ff172b83c7d517b,
    0x3cf73c5aec1a0547, 0x3ff18af9388c8dea, 0x3d0673a724b46d55,
    0x3ff1a35beb6fcb75, 0xbd03dd2c819e0908, 0x3ff1bbe084045cd4,
    0x3d107b9a3e9b6a86, 0x3ff1d4873168b9aa, 0xbd136c3949dfc34e,
    0x3ff1ed5022fcd91d, 0x3d07039d1ea652dc, 0x3ff2063b88628cd6,
    0xbd03118ae698d206, 0x3ff21f49917ddc96, 0xbcf7c551db68456f,
    0x3ff2387a6e756238, 0xbd1045c6a6d3eecb, 0x3ff251ce4fb2a63f,
    0xbd00db2bd14acf32, 0x3ff26b4565e27cdd, 0xbcf77bf4b6a48214,
    0x3ff284dfe1f56381, 0x3d1063b457a17edb, 0x3ff29e9df51fdee1,
    0xbcfb5d8e0885ab1b, 0x3ff2b87fd0dad990, 0x3cb5038687737bee,
    0x3ff2d285a6e4030b, 0xbd03a1fee8c9225c, 0x3ff2ecafa93e2f56,
    0xbce5b2c9eff60911, 0x3ff306fe0a31b715, 0xbcfbd9046b69ea24,
    0x3ff32170fc4cd831, 0xbd000e3e54fb7d75, 0x3ff33c08b26416ff,
    0xbd06fc3180aac683, 0x3ff356c55f929ff1, 0x3d005491f94cc017,
    0x3ff371a7373aa9cb, 0x3d0a6409cdf25d3a, 0x3ff38cae6d05d866,
    0x3d120e5f6745f2e3, 0x3ff3a7db34e59ff7, 0x3ce9b570deeb4717,
    0x3ff3c32dc313a8e5, 0x3d121abaf1248342, 0x3ff3dea64c123422,
    0xbcff31b9fb32e2e4, 0x3ff3fa4504ac801c, 0x3d0b83c7e85e695f,
    0x3ff4160a21f72e2a, 0x3cd1c8d3f3908470, 0x3ff431f5d950a897,
    0x3cf452cbd4449600, 0x3ff44e086061892d, 0xbcbbf96ee8afb9fb,
    0x3ff46a41ed1d0057, 0xbd10283b91b051a3, 0x3ff486a2b5c13cd0,
    0xbce637bd8150db7d, 0x3ff4a32af0d7d3de, 0xbd0cd9f521d33a36,
    0x3ff4bfdad5362a27, 0xbcf04715f70da237, 0x3ff4dcb299fddd0d,
    0xbd0b942d586961a7, 0x3ff4f9b2769d2ca7, 0x3d06c785171c0daa,
    0x3ff516daa2cf6642, 0x3d013802b6c9135a, 0x3ff5342b569d4f82,
    0x3cf1f0a88738ea6a, 0x3ff551a4ca5d920f, 0x3cffd7a06db1d675,
    0x3ff56f4736b527da, 0xbd0bb5c29f573dd8, 0x3ff58d12d497c7fd,
    0xbcf3e81d7478cc39, 0x3ff5ab07dd485429, 0xbd07a560f05eeddb,
    0x3ff5c9268a5946b7, 0xbcadfa723ae1bf17, 0x3ff5e76f15ad2148,
    0xbd0d2407ce0f6433, 0x3ff605e1b976dc09, 0x3d04d74bbcd33652,
    0x3ff6247eb03a5585, 0x3d0457f6a88ab15f, 0x3ff6434634ccc320,
    0x3cfd5305865039df, 0x3ff6623882552225, 0x3d0c93b642e08a78,
    0x3ff68155d44ca973, 0xbcd0a350f225390e, 0x3ff6a09e667f3bcd,
    0x3d0c6cdcb8cfcc24, 0x3ff6c012750bdabf, 0x3ce2cec326ee0b73,
    0x3ff6dfb23c651a2f, 0x3cdbff379bac560e, 0x3ff6ff7df9519484,
    0x3cf85304766e7062, 0x3ff71f75e8ec5f74, 0x3cf1669aa6aea2d3,
    0x3ff73f9a48a58174, 0x3d008a8544a7c319, 0x3ff75feb564267c9,
    0x3cffe19bb8ecd7c4, 0x3ff780694fde5d3f, 0xbd07f77c42eaf147,
    0x3ff7a11473eb0187, 0x3cf39ea4b4e0a91d, 0x3ff7c1ed0130c132,
    0xbd0e308095c8fab2, 0x3ff7e2f336cf4e62, 0xbcdfa03bd08bcda3,
    0x3ff80427543e1a12, 0x3d01c4a6d87e2162, 0x3ff82589994cce13,
    0x3d0c01c85abda967, 0x3ff8471a4623c7ad, 0x3cf79da32bfd8963,
    0x3ff868d99b4492ed, 0x3d0e0ce7d31c17b4, 0x3ff88ac7d98a6699,
    0xbd080f72957b0484, 0x3ff8ace5422aa0db, 0xbd056f6cd720fba3,
    0x3ff8cf3216b5448c, 0x3cdf530b22c146b2, 0x3ff8f1ae99157736,
    0xbcf42bc69235780f, 0x3ff9145b0b91ffc6, 0x3d0b766e6aa0a1df,
    0x3ff93737b0cdc5e5, 0x3cd565b633aaadee, 0x3ff95a44cbc8520f,
    0x3ce44c91b60b1f8d, 0x3ff97d829fde4e50, 0x3d0a58fa485235a1,
    0x3ff9a0f170ca07ba, 0x3cff6ff7608a3078, 0x3ff9c49182a3f090,
    0xbce984806660caa6, 0x3ff9e86319e32323, 0xbce582eb35cac3f3,
    0x3ffa0c667b5de565, 0x3d0125694bb46c7e, 0x3ffa309bec4a2d33,
    0xbd038e88295250ef, 0x3ffa5503b23e255d, 0x3d099593455a26b5,
    0x3ffa799e1330b358, 0xbd083bde4707301a, 0x3ffa9e6b5579fdbf,
    0xbcfd72d3f1e40a93, 0x3ffac36bbfd3f37a, 0x3cfb3ad1802c5436,
    0x3ffae89f995ad3ad, 0xbd0445b6038d7018, 0x3ffb0e07298db666,
    0x3d07c789b4248453, 0x3ffb33a2b84f15fb, 0x3ccf667a98d32ac1,
    0x3ffb59728de5593a, 0x3d0801f60c88f9bd, 0x3ffb7f76f2fb5e47,
    0x3ce1eb0404780ad1, 0x3ffba5b030a1064a, 0x3d09df3f08eda153,
    0x3ffbcc1e904bc1d2, 0xbcee4bb29d39c3a3, 0x3ffbf2c25bd71e09,
    0x3d0998b2be294a3f, 0x3ffc199bdd85529c, 0xbcec08f260a0042a,
    0x3ffc40ab5fffd07a, 0xbd0647d6355e9b74, 0x3ffc67f12e57d14b,
    0xbcfe1e92a1c04f0d, 0x3ffc8f6d9406e7b5, 0xbcdc920234dbf34d,
    0x3ffcb720dcef9069, 0xbce0e49a8304ef1f, 0x3ffcdf0b555dc3fa,
    0x3cf7dc824b04c033, 0x3ffd072d4a07897c, 0x3d06d9ab77ff22ef,
    0x3ffd2f87080d89f2, 0x3d072904080a5c48, 0x3ffd5818dcfba487,
    0xbcedc682d68358e2, 0x3ffd80e316c98398, 0x3cfaca05497de9c9,
    0x3ffda9e603db3285, 0xbd05e51917091778, 0x3ffdd321f301b460,
    0xbcfd2ec7bfc90fd9, 0x3ffdfc97337b9b5f, 0x3cfb2b6b3f445f87,
    0x3ffe264614f5a129, 0x3d02277152860520, 0x3ffe502ee78b3ff6,
    0xbcede1319abb2ae2, 0x3ffe7a51fbc74c83, 0xbcfc86cfb6cd46e4,
    0x3ffea4afa2a490da, 0x3d070ed6ccceec4b, 0x3ffecf482d8e67f1,
    0x3d05693ab0188765, 0x3ffefa1bee615a27, 0xbd063124664aaf80,
    0x3fff252b376bba97, 0xbcfd19790d732ab4, 0x3fff50765b6e4540,
    0xbd0309e68da0499f, 0x3fff7bfdad9cbe14, 0x3d05cc2651e079fb,
    0x3fffa7c1819e90d8, 0xbcf0fa4931906b80, 0x3fffd3c22b8f71f1,
    0xbccb71923d729650,
};

struct Apple {
  static MOZ_ALWAYS_INLINE double Power(uint64_t ix, double y, bool negative) {
    /* x = z 2^n and z (1/c) = 1 + r + rlo */
    const uint64_t mantissa = ix & ~kExponent;
    const int i = 2 * int((mantissa + (1ULL << 44)) >> 45);
    const double n = double(int64_t(ix - 0x3fe7f00000000000ULL) >> 52);
    const double invc = D(kAppleLog[i] << 32);
    const double logc = D(kAppleLog[i + 1]);
    const double logcRest = D(kAppleLog[i] >> 32 << 32);
    const double z = D(mantissa | kOne);
    const double zhi = D(B(z) >> 21 << 21);
    const double product = invc * z;
    const double r = product - 1.0;
    const double rlo = FMA(invc, z - zhi, FMA(invc, zhi, -product));

    /* log2(1 + r + rlo) = s + slo + q */
    double q = FMA(r, -0x1.714b312ffc98ep-3, 0x1.a619f928980a6p-3);
    q = FMA(r, q, -0x1.ec709dd391af8p-3);
    q = FMA(r, q, 0x1.2776c50e28d61p-2);
    q = FMA(r, q, -0x1.71547652b82c7p-2);
    const double r2 = r * r;
    q = (r2 * r2) * q;
    constexpr double kB3 = 0x1.ec709dc3a04p-2;
    constexpr double kB2 = -0x1.71547652b82fep-1;
    constexpr double kB1 = 0x1.71547652b82fep0;
    const double b = FMA(kB3, r, kB2);
    double blo = FMA(0x1.746f307c00c8ep-58, r, -0x1.77aa5cbc36d0fp-57);
    blo = FMA(kB3, rlo, blo);
    blo = FMA(kB3, r, -(b - kB2)) + blo;
    const double a = FMA(b, r, kB1);
    double alo = FMA(blo, r, 0x1.777cbae0ed1aap-56);
    alo = FMA(b, rlo, alo);
    alo = FMA(b, r, -(a - kB1)) + alo;
    const double s = a * r;
    double slo = FMA(a, rlo, alo * r);
    slo = FMA(a, r, -s) + slo;

    /* log2(x) = hi + lo, the last bit of hi is 0 */
    const double hi = D(B(((n + logc) + s) + q) & ~1ULL);
    const double lo = (logcRest + ((((n - hi) + logc) + s) + q)) + slo;

    /* 128 y log2(x) = ehi + elo = k + f + elo */
    const double y128 = y * 128.0;
    const double ehi = y128 * hi;
    const double elo = FMA(y128, lo, FMA(y128, hi, -ehi));
    if (ehi > 131200.0) {
      return negative ? -kInfinity : kInfinity;
    }
    if (ehi < -137600.0) {
      return negative ? -0.0 : 0.0;
    }
    const double floor = std::floor(ehi);
    const uint64_t k = uint64_t(int64_t(floor));
    const double f = ehi - floor;
    const double g = (elo - D(kAppleExp[2 * (k & 127) + 1])) + f;
    double p = FMA(f, 0x1.5e52272171bcdp-45, 0x1.3b2a8abdac87bp-35);
    p = FMA(f, p, 0x1.c6b08d783107ap-26);
    p = FMA(g, p, 0x1.ebfbdff82bda7p-17);
    p = FMA(g, p, 0x1.62e42fefa39efp-8);
    p = g * p;

    /* k's exponent in two factors, because the result can be subnormal. */
    const uint64_t first = (k << 44) & kExponent;
    const uint64_t second = ((k << 45) & kExponent) - first;
    const double scale =
        D((first ^ (negative ? kSign : 0)) + kAppleExp[2 * (k & 127)]);
    return FMA(scale, p, scale) * D(second + kOne);
  }
};

/* 0: not an integer, 1: odd, 2: even. iy is a non-zero finite double's bits. */
MOZ_ALWAYS_INLINE int CheckInt(uint64_t iy) {
  const int e = int(iy >> 52 & 0x7ff);
  if (e < 0x3ff) {
    return 0;
  }
  if (e > 0x3ff + 52) {
    return 2;
  }
  const uint64_t one = 1ULL << (0x3ff + 52 - e);
  return iy & (one - 1) ? 0 : iy & one ? 1 : 2;
}

/* All libraries agree where the result is exact, or too large or too small. */
template <typename Library>
MOZ_ALWAYS_INLINE double Pow(double x, double y) {
  if (y == 1.0) {
    return x;
  }
  uint64_t ix = B(x);
  bool negative = false;
  if (x < 0) {
    const int kind = CheckInt(B(y));
    if (!kind) {
      return (x - x) / (x - x);
    }
    negative = kind == 1;
    ix &= ~kSign;
  }
  if (ix == kOne) {
    return negative ? -1.0 : 1.0;
  }
  const uint32_t exponent = uint32_t(B(y) >> 52) & 0x7ff;
  if (exponent < 0x3be) {
    return ix > kOne ? 1.0 + y : 1.0 - y;
  }
  if (exponent >= 0x43e) {
    return (ix > kOne) == (y > 0) ? kInfinity : 0.0;
  }
  if (ix >> 52 == 0) {
    ix = (B(D(ix) * 0x1p52) & ~kSign) - (52ULL << 52);
  }
  return Library::Power(ix, y, negative);
}

#if defined(__x86_64__) || defined(_M_X64)
/* With FMA3's instructions; without them each FMA() is a call into the C
   library. */
template <typename Library>
__attribute__((target("fma"))) double PowFma3(double x, double y) {
  return Pow<Library>(x, y);
}
#endif

template <typename Library>
double IdentityPow(double x, double y) {
  if (!std::isfinite(x) || !std::isfinite(y) || x == 0 || y == 0) {
    return std::pow(x, y);
  }
#if defined(__x86_64__) || defined(_M_X64)
  if (mozilla::supports_fma3()) {
    return PowFma3<Library>(x, y);
  }
#endif
  return Pow<Library>(x, y);
}

}  // namespace

double js::GlibcPow(double x, double y) { return IdentityPow<Glibc>(x, y); }
double js::ApplePow(double x, double y) { return IdentityPow<Apple>(x, y); }
