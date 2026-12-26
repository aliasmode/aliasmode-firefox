/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

#ifndef ASTCDECODER_H_
#define ASTCDECODER_H_

#include <cstddef>
#include <cstdint>

namespace mozilla::webgl {

constexpr size_t kAstcBlockBytes = 16;

// Decodes one ASTC image of `width` by `height` pixels to RGBA8, rows without
// padding. `blocks` holds a block for every started `blockWidth` by
// `blockHeight` pixels. `srgb` says that the format is one of the
// SRGB8_ALPHA8 formats, which hold no values above 1.
void DecodeAstc(const uint8_t* blocks, uint32_t width, uint32_t height,
                uint32_t blockWidth, uint32_t blockHeight, bool srgb,
                uint8_t* out);

}  // namespace mozilla::webgl

#endif  // ASTCDECODER_H_
