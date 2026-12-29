/* -*- Mode: C++; tab-width: 8; indent-tabs-mode: nil; c-basic-offset: 2 -*-
 * vim: set ts=8 sts=2 et sw=2 tw=80:
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

/*
 * The functions of the C library whose results a page can read: CSS, colors,
 * SVG, DOMMatrix, canvas and pointer events use them. The C libraries of
 * Windows, macOS and Linux round a few results in a hundred another way, and a
 * page can tell the systems apart by that.
 *
 * For an identity of another system than this one, these give the last bit
 * that Firefox has on that system. Otherwise they are the functions of the C
 * library. Rust has them from servo/components/style/claimed_math.rs, and
 * Math.sin and the others from js/src/builtin/UcrtMath.h and IdentityPow.h.
 */

#ifndef ClaimedMath_h
#define ClaimedMath_h

namespace ClaimedMath {

template <typename T>
struct SineAndCosine {
  T sine;
  T cosine;
};

// Code that needs both must ask for both. For sin(x) and cos(x) side by side
// the compiler calls a function of its own on macOS, whose results have other
// last bits.
SineAndCosine<double> SinAndCos(double x);
SineAndCosine<float> SinAndCos(float x);

double Sin(double x);
double Cos(double x);
double Tan(double x);
float Tan(float x);
double Atan(double x);
double Atan2(double y, double x);
float Atan2(float y, float x);
float Exp(float x);
double Hypot(double x, double y);

}  // namespace ClaimedMath

#endif /* ClaimedMath_h */
