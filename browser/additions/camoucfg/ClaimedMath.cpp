/* -*- Mode: C++; tab-width: 8; indent-tabs-mode: nil; c-basic-offset: 2 -*-
 * vim: set ts=8 sts=2 et sw=2 tw=80:
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

#include "ClaimedMath.h"

#include <cmath>

#include "ClaimedMathLibrary.h"
#include "MaskConfig.hpp"

namespace ClaimedMath {

namespace {

// Null for the functions of this system.
const Library* ClaimedLibrary() {
  static const Library* const library = []() -> const Library* {
#ifdef HAVE_64BIT_BUILD
    switch (MaskConfig::ClaimedOS()) {
#ifndef XP_WIN
      case MaskConfig::SpoofedOS::Windows:
        return &WindowsLibrary();
#endif
      case MaskConfig::SpoofedOS::MacOS:
        return &MacLibrary();
      case MaskConfig::SpoofedOS::Linux:
        return &LinuxLibrary();
      default:
        break;
    }
#endif
    return nullptr;
  }();
  return library;
}

// The functions of a library are for a range of numbers. Outside of it all
// libraries agree, or a page has no use for the result.
bool IsBetween(double lowest, double x, double highest) {
  return std::abs(x) >= lowest && std::abs(x) < highest;
}
constexpr double kInfinity = HUGE_VAL;

float Round(double x) { return static_cast<float>(x); }

}  // namespace

SineAndCosine<double> SinAndCos(double x) {
  const Library* claimed = ClaimedLibrary();
  if (claimed && IsBetween(0x1p-60, x, kInfinity)) {
    return claimed->sin_and_cos(x);
  }
  return {std::sin(x), std::cos(x)};
}

SineAndCosine<float> SinAndCos(float x) {
  const Library* claimed = ClaimedLibrary();
  if (claimed && std::isfinite(x)) {
    return claimed->sin_and_cosf(x);
  }
  return {std::sin(x), std::cos(x)};
}

double Sin(double x) {
  const Library* claimed = ClaimedLibrary();
  return claimed && IsBetween(0x1p-60, x, kInfinity) ? claimed->sin(x)
                                                     : std::sin(x);
}

double Cos(double x) {
  const Library* claimed = ClaimedLibrary();
  return claimed && IsBetween(0x1p-60, x, kInfinity)
             ? claimed->sin_and_cos(x).cosine
             : std::cos(x);
}

double Tan(double x) {
  const Library* claimed = ClaimedLibrary();
  return claimed && IsBetween(0x1p-60, x, kInfinity) ? claimed->tan(x)
                                                     : std::tan(x);
}

float Tan(float x) {
  const Library* claimed = ClaimedLibrary();
  if (!claimed) {
    return std::tan(x);
  }
  return claimed->tanf && std::isfinite(x) ? claimed->tanf(x)
                                           : Round(Tan(double{x}));
}

double Atan(double x) {
  const Library* claimed = ClaimedLibrary();
  return claimed && IsBetween(0x1p-60, x, kInfinity) ? claimed->atan(x)
                                                     : std::atan(x);
}

double Atan2(double y, double x) {
  const Library* claimed = ClaimedLibrary();
  return claimed && IsBetween(0x1p-200, y, 0x1p+200) &&
                 IsBetween(0x1p-200, x, 0x1p+200)
             ? claimed->atan2(y, x)
             : std::atan2(y, x);
}

float Atan2(float y, float x) {
  const Library* claimed = ClaimedLibrary();
  if (!claimed) {
    return std::atan2(y, x);
  }
  return claimed->atan2f && std::isfinite(x) && std::isfinite(y) &&
                 (x != 0 || y != 0)
             ? claimed->atan2f(y, x)
             : Round(std::atan2(double{y}, double{x}));
}

float Exp(float x) {
  const Library* claimed = ClaimedLibrary();
  if (!claimed) {
    return std::exp(x);
  }
  return claimed->expf && std::abs(x) < 128 ? claimed->expf(x)
                                            : Round(std::exp(double{x}));
}

double Hypot(double x, double y) {
  const Library* claimed = ClaimedLibrary();
  return claimed && IsBetween(0x1p-400, x, 0x1p+400) &&
                 IsBetween(0x1p-400, y, 0x1p+400)
             ? claimed->hypot(x, y)
             : std::hypot(x, y);
}

}  // namespace ClaimedMath

using namespace ClaimedMath;

// For servo/components/style/claimed_math.rs, which calls the others only if
// the first is true.
extern "C" {

bool ClaimedMath_IsOfAnotherSystem() { return ClaimedLibrary() != nullptr; }

float ClaimedMath_Sin(float x) {
  const Library& claimed = *ClaimedLibrary();
  return claimed.sinf && std::isfinite(x) ? claimed.sinf(x) : SinAndCos(x).sine;
}

float ClaimedMath_Cos(float x) {
  const Library& claimed = *ClaimedLibrary();
  return claimed.cosf && std::isfinite(x) ? claimed.cosf(x)
                                          : SinAndCos(x).cosine;
}

void ClaimedMath_SinAndCos(float x, float* sine, float* cosine) {
  const SineAndCosine<float> both = SinAndCos(x);
  *sine = both.sine;
  *cosine = both.cosine;
}

float ClaimedMath_Tan(float x) { return Tan(x); }

float ClaimedMath_Asin(float x) {
  const Library& claimed = *ClaimedLibrary();
  return claimed.asinf && std::abs(x) <= 1 ? claimed.asinf(x)
                                           : Round(std::asin(double{x}));
}

float ClaimedMath_Acos(float x) {
  const Library& claimed = *ClaimedLibrary();
  return claimed.acosf && std::abs(x) <= 1 ? claimed.acosf(x)
                                           : Round(std::acos(double{x}));
}

float ClaimedMath_Atan(float x) {
  const Library& claimed = *ClaimedLibrary();
  return claimed.atanf && !std::isnan(x) ? claimed.atanf(x)
                                         : Round(std::atan(double{x}));
}

float ClaimedMath_Atan2(float y, float x) { return Atan2(y, x); }

float ClaimedMath_Exp(float x) { return Exp(x); }

float ClaimedMath_Ln(float x) {
  const Library& claimed = *ClaimedLibrary();
  return claimed.logf && x >= 0x1p-126f && std::isfinite(x)
             ? claimed.logf(x)
             : Round(std::log(double{x}));
}

float ClaimedMath_Powf(float x, float y) {
  const Library& claimed = *ClaimedLibrary();
  // The power is far inside the range of the exponents of a float.
  return claimed.powf && x >= 0x1p-126f && y != 0 &&
                 std::abs(double{y} * std::log2(double{x})) < 120
             ? claimed.powf(x, y)
             : Round(std::pow(double{x}, double{y}));
}

float ClaimedMath_Cbrt(float x) {
  const Library& claimed = *ClaimedLibrary();
  return claimed.cbrtf && std::isfinite(x) && x != 0
             ? claimed.cbrtf(x)
             : Round(std::cbrt(double{x}));
}

}  // extern "C"
