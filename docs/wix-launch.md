# Launch on Wix: checklist

Decision: ADR 0029 (Wix as the backend, our Nuxt storefront in front). Tick each step and note the date. Wix changes its menus often:
where a step says "check", look it up in the Wix Help Center before relying on it.

## 1. Account and plan
- [ ] Create the Wix site for Klarfon with Wix Stores.
- [ ] Choose a plan that allows online payments (check the current plans and prices;
      not checked here).
- [ ] Connect the domain klarfon.de.
- [ ] Check which catalog version the store uses: if the first field when creating a
      product is "Images and videos", it is the previous version and our export
      format does not fit. Our export is for the new product catalog.

## 2. Products
- [ ] In our admin: Teile > "Als Wix-CSV exportieren" (or
      `python manage.py export_wix_csv wix.csv`).
- [ ] Photos: Wix downloads each photo from its link, so the links must be public.
      Until our API runs on staging or production, export with `--no-media` and upload
      the photos in Wix by hand.
- [ ] Import into Wix Stores (Products > Import). First try a file with 3 products and
      look at them in Wix: name, price, description, stock, categories.
- [ ] Limits of the import: 10,000 rows and 15 MB per file; photos can take up to an
      hour to appear.
- [ ] After every price or stock change in our admin: export again and import again
      (Wix matches products by `handle`; check whether it updates or duplicates).
- [ ] No ribbons or badges on products. The quality score is only written as
      "Klarfon-Qualitätsbewertung (eigene Einschätzung)"; never "geprüft",
      "zertifiziert", "unabhängig" or "Testsieger".

## 3. Payment, shipping, tax
- [ ] Connect a payment provider (check which ones Wix offers for Germany).
- [ ] Shipping rates for Germany as in our Shipping policy.
- [ ] Tax: 19 % VAT, prices shown including VAT; seller data (name, address, VAT ID)
      on Wix invoices. Tax advisor checks one Wix invoice before launch.

## 4. Legal (lawyer)
- [ ] Impressum, AGB, Widerrufsbelehrung with Muster-Widerrufsformular, Datenschutz:
      the lawyer's texts (the same as in our admin, Legal pages).
- [ ] Withdrawal button, required since 19 June 2026: Wix had no built-in one in
      July 2026; apps such as "EU Shop Kit" or "Cooloff Widerrufsbutton" exist. The
      lawyer confirms the chosen one.
- [ ] Cookie banner and consent for tracking (needed once ad pixels are added).
- [ ] Product safety (GPSR): our export writes manufacturer, EU contact and safety
      notes into each description; check they show on the product page.
- [ ] Warranty: 24 months for new parts, 12 for used ones only with the customer's
      separate agreement (ADR 0019).

## 5. Running orders by hand
- [ ] New order in Wix: order the part from the supplying shop or at the Berlin
      market, ship it, enter carrier and tracking number in Wix.
- [ ] Withdrawal or return: refund in Wix once the part is back or proof of sending
      exists; within 14 days of the declaration.
- [ ] Keep a simple list per supplier of what was bought for which order (for the
      books and for comparing purchase prices).

## 6. Sales channels and ads
- [ ] Google: connect the Wix store to Google Merchant Center. YouTube Shopping in
      Germany also reads Merchant Center data. Product ads on Google and YouTube then
      run from Google Ads.
- [ ] Meta (Facebook, Instagram): connect the catalog, then catalog ads in Meta Ads
      Manager.
- [ ] TikTok: catalog for TikTok ads. TikTok Shop (checkout inside TikTok) only after
      checking invoices and returns there.
- [ ] Marketplaces later (Amazon, eBay, Kaufland, Otto): Wix sales channels or an app
      such as LitCommerce.
- [ ] Each ad pixel only with consent (cookie banner above).

## 7. Before the first real order
- [ ] One test order with a real card and a refund.
- [ ] Withdrawal button tried once on a phone.
- [ ] Order and shipping emails read once.

Sources (read 2026-11-09): Wix Help Center articles on importing products (new
catalog) and on sales channels; eRecht24 overview of the withdrawal button (status
15 July 2026); coverage of YouTube Shopping's German launch (September 2026).
