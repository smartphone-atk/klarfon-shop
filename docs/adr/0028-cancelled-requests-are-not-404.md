# 0028 A cancelled request is not "page not found"

Status: accepted. Date: 2026-11-04. Follows the fix for false 404s (#28).

- Nuxt 4 (4.6.2, `nuxt/dist/app/composables/asyncData.js`, read 2026-11-04) cancels a
  request when the same data is requested again or the page is left before it
  finished loading. The cancelled request ends with status "idle" and neither data
  nor error.
- Our pages read "no data, no error" as a missing record. Clicking on quickly (home →
  brand → device before the brand page has loaded) cancelled the brand page's
  request; it found no brand in the empty list and threw a full-page 404 over the
  device page the user had already moved on to. Reproduced locally in 4 of 100 runs
  of the end-to-end path; it is the intermittent end-to-end failure.
- Now home, brand, device, product and legal pages:
  - fetch a cancelled request once more (`retryIfCancelled`);
  - if it is still cancelled, the page is being left: they throw a non-fatal error
    (`leftPageError`), which never covers the next page;
  - count empty data as missing only when the request actually finished
    (`isMissing`, status "success").
- A record that really does not exist still gets the API's 404; an API that is down
  still gives 503. After the change: 0 of 100 runs failed.
