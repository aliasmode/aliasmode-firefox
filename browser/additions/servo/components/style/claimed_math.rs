/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

//! The mathematics functions whose results a page can read. For an identity of
//! another system than this one, their last bits are those of that system's C
//! library: camoucfg/ClaimedMath.h.

#![allow(unsafe_code)]

unsafe extern "C" {
    fn ClaimedMath_IsOfAnotherSystem() -> bool;
    fn ClaimedMath_SinAndCos(x: f32, sine: &mut f32, cosine: &mut f32);
}

fn is_of_another_system() -> bool {
    unsafe { ClaimedMath_IsOfAnotherSystem() }
}

macro_rules! functions {
    ($($name:ident = $claimed:ident($x:ident $(, $y:ident)?);)*) => {
        unsafe extern "C" {
            $(fn $claimed($x: f32 $(, $y: f32)?) -> f32;)*
        }

        $(
            #[doc = concat!("`f32::", stringify!($name), "` of the claimed system.")]
            #[inline]
            pub fn $name($x: f32 $(, $y: f32)?) -> f32 {
                if is_of_another_system() {
                    unsafe { $claimed($x $(, $y)?) }
                } else {
                    $x.$name($($y)?)
                }
            }
        )*
    };
}

functions! {
    sin = ClaimedMath_Sin(x);
    cos = ClaimedMath_Cos(x);
    tan = ClaimedMath_Tan(x);
    asin = ClaimedMath_Asin(x);
    acos = ClaimedMath_Acos(x);
    atan = ClaimedMath_Atan(x);
    atan2 = ClaimedMath_Atan2(y, x);
    exp = ClaimedMath_Exp(x);
    ln = ClaimedMath_Ln(x);
    powf = ClaimedMath_Powf(x, y);
    cbrt = ClaimedMath_Cbrt(x);
}

/// `f32::log` of the claimed system.
#[inline]
pub fn log(x: f32, base: f32) -> f32 {
    ln(x) / ln(base)
}

/// `f32::sin_cos` of the claimed system. Code that needs both must ask for
/// both: macOS has a function of its own for them, with other last bits.
#[inline]
pub fn sin_cos(x: f32) -> (f32, f32) {
    if !is_of_another_system() {
        return x.sin_cos();
    }
    let (mut sine, mut cosine) = (0., 0.);
    unsafe { ClaimedMath_SinAndCos(x, &mut sine, &mut cosine) };
    (sine, cosine)
}
