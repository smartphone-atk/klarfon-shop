# 0015 Smaller image copies for the shop

Status: accepted. Date: 2026-10-28.

- Every product photo gets WebP copies 400 and 800 px wide, made when the image is
  saved (Pillow, quality 80). A copy is never wider than the original; photos are
  turned upright first (EXIF orientation) and the copies carry no metadata.
- The original keeps its full size: Merchant Center gets it (it wants large images)
  and it is the largest entry in `srcset`.
- Copies live next to the original in the public storage (`parts/<name>-400w.webp`),
  are listed on `PartImage.variants` with the original they belong to, and are
  rebuilt and the old ones deleted when a new photo is uploaded.
- API: each image has `variants` (url, width, height). Storefront: `srcset` with
  `sizes` matching the layout (gallery up to 28rem, card columns, 4rem thumbs).
- Existing images: `manage.py build_image_variants` (`--all` rebuilds everything).
- Measured with a 2000 px test photo (294 KB JPEG): a phone loads the 800 px copy
  (44 KB) instead; page weight 634 → about 380 KB, Lighthouse mobile performance
  84–86 → 90–97, largest contentful paint 3.6–3.8 s → 2.2–3.0 s.
- Originals lose their metadata on upload: they are turned upright and saved again
  (JPEG and WebP at quality 92, PNG optimised; other formats become PNG) without
  EXIF (GPS, camera, date) or text chunks; the colour profile stays. Re-saving was
  chosen over lossless stripping: one code path for all formats, no extra library,
  no visible loss. Photos stored earlier: `build_image_variants --clean-originals`.
- Deleting a product image deletes the original and its copies from storage, after
  the database change is committed (a rolled-back delete keeps the files).
