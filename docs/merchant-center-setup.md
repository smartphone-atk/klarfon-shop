# Google Merchant Center setup (Merchant API v1)

Klarfon pushes products to Merchant Center with `python manage.py sync_merchant_center`
(the scheduler runs it every 5 minutes; it sends only new and changed products and
removes products that are no longer sellable). These steps create what it needs.
Checked against Google's Merchant API docs on 2026-10-28; Google renames menus often.

1. **Merchant Center account.** Create one at merchants.google.com with the Klarfon
   Google account. Business country Germany, website = the shop domain. Verify and
   claim the domain when asked. Note the **Merchant Center account ID** (top right).
2. **Shipping and returns in Merchant Center.** Set shipping for Germany (free while
   the shop fee is 0 EUR) and the return policy from the final AGB.
3. **Google Cloud project.** At console.cloud.google.com create a project, e.g.
   "klarfon-merchant". Enable the **Merchant API** under "APIs & Services > Library".
4. **Register the project with Merchant Center** (required once for Merchant API).
   Follow Google's current "Register as a developer" step in the Merchant API docs,
   using your developer email.
5. **Service account.** In the Cloud project: "IAM & Admin > Service accounts >
   Create". No project roles needed. Then "Keys > Add key > JSON". The browser
   downloads a key file. **Keep this file secret. Never email it or commit it.**
6. **Give the service account access to Merchant Center.** In Merchant Center:
   "Settings > People and access > Add person", enter the service account email
   (…@….iam.gserviceaccount.com), role **Standard** (or Admin).
7. **API data source.** In Merchant Center: "Settings > Data sources > Add product
   source", choose **API** as the input method, language **German (de)**, feed label
   **DE**, country Germany. Open the new source and note its **data source ID**.
8. **Configure Klarfon** (Render dashboard, not the repository):
   - open the cron job `klarfon-merchant-sync` > Environment > Secret Files, add a file
     named `google-merchant.json` and paste the key file's content. Render mounts it
     at `/etc/secrets/google-merchant.json`, which `render.yaml` already sets as
     `GOOGLE_APPLICATION_CREDENTIALS`;
   - enter `MERCHANT_ACCOUNT_ID` and `MERCHANT_DATA_SOURCE_ID` on the same service;
   - delete the downloaded key file from your computer once it works.
9. **Test.** For a dry run, set the cron job's command temporarily to
   `python manage.py sync_merchant_center --dry-run`, click "Trigger Run" and read the
   logs: they show what would be sent. Set the command back afterwards.
   Then run it without `--dry-run` and check "Products" in Merchant Center (processing
   can take up to a few hours). Products without an image are skipped and reported.

Only sellable parts with at least one image (min. 500 × 500 px) are sent. Price is gross
EUR, identifiers: a valid EAN as GTIN, otherwise `identifierExists = false`.
