/* -*- Mode: C++; tab-width: 8; indent-tabs-mode: nil; c-basic-offset: 2 -*-
 * vim: set ts=8 sts=2 et sw=2 tw=80:
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

/*
 * pow(x, y) as the C library of another system computes it, to the last bit,
 * for a build that presents as that system: Math.pow is the one Math function
 * whose result Firefox takes from the system on macOS and Linux. UcrtMath.h has
 * the one of Windows.
 *
 * GlibcPow: glibc 2.28 and later, on x64 with FMA3 and on ARM64.
 * ApplePow: macOS 15 and 26 on an Apple chip. An Intel Mac has another library,
 * whose result differs in one of about 100,000 ordinary powers.
 */

#ifndef builtin_IdentityPow_h
#define builtin_IdentityPow_h

namespace js {

double GlibcPow(double x, double y);
double ApplePow(double x, double y);

}  // namespace js

#endif /* builtin_IdentityPow_h */
