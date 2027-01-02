/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

//! Letters as FreeType's light hinting leaves them, which is how Firefox
//! measures them on Linux. gfxFont::GetClaimedGlyphBounds asks for them in a
//! Linux identity on another OS.

use harfbuzz::sys::{
    hb_blob_destroy, hb_blob_get_data, hb_blob_t, hb_face_destroy, hb_face_reference,
    hb_face_reference_table, hb_face_t,
};
use skrifa::raw::model::{Blob, NormalizedCoord};
use skrifa::{
    DrawMemory, Font, GlyphId, HintOptions, OutlineSource, PathSink, RasterTarget, ScalerFont, Tag,
};
use std::{ptr, slice, sync::Arc};

struct Face(*mut hb_face_t);

// HarfBuzz counts its references with atomics, and a face only reads.
unsafe impl Send for Face {}
unsafe impl Sync for Face {}

impl Drop for Face {
    fn drop(&mut self) {
        unsafe { hb_face_destroy(self.0) }
    }
}

impl Face {
    fn table(&self, tag: Tag) -> Option<Blob> {
        let tag = u32::from_be_bytes(tag.to_be_bytes());
        let table = Table(unsafe { hb_face_reference_table(self.0, tag) });
        if table.as_ref().is_empty() {
            return None;
        }
        let table: Arc<dyn AsRef<[u8]> + Send + Sync> = Arc::new(table);
        Some(table.into())
    }
}

struct Table(*mut hb_blob_t);

unsafe impl Send for Table {}
unsafe impl Sync for Table {}

impl Drop for Table {
    fn drop(&mut self) {
        unsafe { hb_blob_destroy(self.0) }
    }
}

impl AsRef<[u8]> for Table {
    fn as_ref(&self) -> &[u8] {
        let mut length = 0;
        let data = unsafe { hb_blob_get_data(self.0, &mut length) };
        if data.is_null() {
            return &[];
        }
        unsafe { slice::from_raw_parts(data.cast(), length as usize) }
    }
}

/// The box of all points of an outline, as FT_Outline_Get_CBox takes it.
#[derive(Default)]
struct PointBox(Option<[f32; 4]>);

impl PointBox {
    fn add(&mut self, x: f32, y: f32) {
        let [left, bottom, right, top] = self.0.unwrap_or([x, y, x, y]);
        self.0 = Some([left.min(x), bottom.min(y), right.max(x), top.max(y)]);
    }
}

impl PathSink for PointBox {
    fn move_to(&mut self, x: f32, y: f32) {
        self.add(x, y);
    }
    fn line_to(&mut self, x: f32, y: f32) {
        self.add(x, y);
    }
    fn quad_to(&mut self, cx0: f32, cy0: f32, x: f32, y: f32) {
        self.add(cx0, cy0);
        self.add(x, y);
    }
    fn curve_to(&mut self, cx0: f32, cy0: f32, cx1: f32, cy1: f32, x: f32, y: f32) {
        self.add(cx0, cy0);
        self.add(cx1, cy1);
        self.add(x, y);
    }
    fn close(&mut self) {}
}

/// A scaler for `face` at a size in pixels, or null for a font without outlines.
#[no_mangle]
pub unsafe extern "C" fn harfbuzz_glue_light_scaler_new(
    face: *mut hb_face_t,
    size: f32,
    coords: *const i32,
    num_coords: u32,
) -> *mut ScalerFont {
    let face = Face(hb_face_reference(face));
    let tables: Arc<dyn Fn(Tag) -> Option<Blob> + Send + Sync> =
        Arc::new(move |tag| face.table(tag));
    let Some(font) = Font::new(tables, 0) else {
        return ptr::null_mut();
    };
    // FreeType's light mode leaves only CFF outlines to the hints of the font.
    let hints = match font.outline_glyphs().source() {
        Some(OutlineSource::Glyf) => HintOptions::auto(),
        Some(_) => HintOptions::interpreter(),
        None => return ptr::null_mut(),
    };
    let coords = if num_coords == 0 {
        &[]
    } else {
        slice::from_raw_parts(coords, num_coords as usize)
    };
    let font = font
        .instance_builder()
        .normalized_coords(coords.iter().map(|&c| NormalizedCoord::from_bits(c as i16)))
        .build();
    Box::into_raw(Box::new(ScalerFont::hinted(
        font,
        size,
        hints.with_target(RasterTarget::Light),
    )))
}

/// Writes the left, top, right and bottom of a glyph in whole pixels, counted
/// downwards: FreeType rounds the box of a hinted glyph outwards.
#[no_mangle]
pub unsafe extern "C" fn harfbuzz_glue_light_scaler_get_box(
    scaler: &ScalerFont,
    glyph: u32,
    bounds: &mut [i32; 4],
) -> bool {
    let mut points = PointBox::default();
    if let Some(outline) = scaler.outline(GlyphId::new(glyph)) {
        if outline.draw(DrawMemory::Scratch, &mut points).is_err() {
            return false;
        }
    }
    *bounds = points.0.map_or([0; 4], |[left, bottom, right, top]| {
        let units = |v: f32| (v * 64.0).round() as i32;
        let (down, up) = (|v: f32| units(v) >> 6, |v: f32| (units(v) + 63) >> 6);
        [down(left), -up(top), up(right), -down(bottom)]
    });
    true
}

#[no_mangle]
pub unsafe extern "C" fn harfbuzz_glue_light_scaler_delete(scaler: *mut ScalerFont) {
    if !scaler.is_null() {
        drop(Box::from_raw(scaler));
    }
}
