# 0010 Own invoicing, customer emails and merchant statements

Status: accepted (own invoicing chosen by the owner on 2026-10-28; to be reviewed by
the tax advisor before the first real invoice). Supersedes the accounting-tool plan.

## Invoicing
- Klarfon issues its own invoices (app `invoicing`), one per paid order, in the same
  database transaction as the payment.
- Numbers are gap-free per year (`RE-2026-00001`): the yearly counter row is locked
  while a number is taken, so a rolled-back payment also gives its number back.
- Invoices are immutable: save()/delete() refuse after creation and a PostgreSQL
  trigger rejects every UPDATE and DELETE. Corrections are cancellation invoices with
  their own number and negated amounts.
- Each invoice snapshots seller data (admin "Seller profile", blocked until name,
  address and a tax number or VAT ID exist), buyer name and billing address (Stripe
  now requires the billing address), lines, VAT per rate and totals equal to the order.
- The PDF (reportlab 5.0.1, built-in Helvetica) is written once, with its sha256 stored.
  Files live under MEDIA_ROOT (a Docker volume) and are never served publicly: only
  through the guest order code or the admin.
- If an invoice cannot be issued, the payment still succeeds, the confirmation goes
  out without the PDF and the team gets an alert.

## For the tax advisor (not decided here)
- Mandatory content per §14 UStG for this business and legal form.
- Delivery date wording ("Lieferdatum entspricht dem Rechnungsdatum").
- VAT on shipping (mixed rates with shipping are refused until decided).
- Retention period and backup of the invoice files (session 8).
- Kleinunternehmer status of Klarfon is not supported by this code.

## Customer emails
- Styled HTML (inline CSS, table layout, placeholder brand colours until the Figma
  export) with a plain-text alternative. Merchant emails use the same layout.
- Order confirmation when paid (once, even for repeated events), with the invoice PDF.
  One shipping email per shipment with carrier, tracking and "Sendung n von m".
- Email links to the order page use a code derived from SECRET_KEY (HMAC of the order
  number), so nothing is stored. Rotating SECRET_KEY invalidates old email links.
- AGB, Widerrufsbelehrung and Muster-Widerrufsformular are a marked placeholder in the
  confirmation. Do not go live before the lawyer supplies them.

## Merchant statement
- Admin: per merchant and month, a CSV (semicolon, UTF-8 with BOM for Excel) of shipped
  lines with purchase prices and a total. Invoice or Gutschrift: tax advisor.
- Extended by ADR 0025: VAT, returns, month overview and recorded payouts.
