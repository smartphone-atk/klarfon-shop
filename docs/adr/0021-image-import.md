# 0021 Product photos in bulk from a ZIP

Status: accepted. Date: 2026-10-28.

- Photos are added in bulk from a ZIP: in the admin (Part images → "Aus ZIP
  importieren") or with `manage.py import_images bilder.zip [--commit]`. It completes
  the catalogue import (ADR 0020), which leaves images out.
- The file name says where a photo goes: `<slug>.jpg` is the part's first photo,
  `<slug>-3.jpg` its third (1 to 20). The whole name is tried as a slug first, so a
  part whose slug ends in a number still gets `<slug>.jpg`. Folders inside the ZIP do
  not matter; `__MACOSX` and hidden files are skipped.
- A photo at a position that already has one replaces it; the old original and its
  copies are deleted once the import is committed. Other positions stay.
- Alt text is the part's title ("… – Bild 3" from the second photo on); it can be
  edited per photo in the admin afterwards.
- Every file is checked before anything is saved: known slug, JPEG, PNG or WebP
  (by content, not only by name), readable by Pillow, at least 500 × 500 px, no
  number used twice. One problem stops the whole ZIP; the admin lists each file.
- Saving goes through `PartImage`, so originals lose their metadata and get their
  WebP copies as in the admin (ADR 0015). Audit entry "partimage.import" per photo.
- Limits against oversized or hostile ZIPs: 300 photos, 15 MB per file (read at most
  one byte past the limit, since ZIP headers can lie), 500 MB unpacked in total.
  The admin takes at most 15 photos per ZIP: it saves within one web request
  (gunicorn's 30 s timeout) at about 0.7 s per photo measured locally, slower on a
  small instance. Larger sets go through the command.
- Storage writes are not part of the database transaction: if saving fails half way
  (unlikely after the checks), already written new files stay in storage unused.
