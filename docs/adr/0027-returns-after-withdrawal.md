# 0027 Returns after a withdrawal

Status: accepted. Date: 2026-11-04. Builds on ADR 0011 (withdrawal button) and 0022
(refunds).

- Where parts go back is a setting, not a rule: admin "Rücksendungs-Einstellung" holds
  the default (Klarfon or the merchant) and Klarfon's return address. Each merchant
  can follow the default or override it ("Rücksendung an": Standard, Händler,
  Klarfon) and has its own return address. A missing address stops the return.
- Admin > the withdrawal (linked to an order) > "Rücksendung anlegen": the team picks
  shipped quantities that are not refunded or announced yet. One return per shipment;
  destination and address are frozen at that moment, so a later settings change does
  not move a return the customer was already told about.
- Emails after commit: the customer gets each package's parts and address and the
  reference to enclose. Each merchant is told which of its parts come back. Parts
  going to the merchant come with a link to confirm receipt: like the order link
  (ADR 0009) a hashed token for this one return only, 30 days, rate-limited, no
  customer email or other merchants' parts on the page.
- Receipt: the merchant's link or "Ware erhalten" in the admin. Proof of sending
  (e.g. a tracking number) can be noted instead. §357 Abs. 4 BGB lets the seller wait
  for one of the two before refunding; the lawyer is to confirm.
- "Erstatten" on the return refunds exactly its lines through the existing Stripe
  flow (cancellation, new invoice if something is kept, merchant statement deducts
  it). It is refused before receipt or proof. When all returns of a withdrawal are
  refunded, the withdrawal is marked handled. A refund that fails at Stripe can be
  started again from the return.
- The 14-day refund deadline (§357 Abs. 1 BGB, from receiving the declaration) is
  shown on the withdrawal and the return. Nothing enforces it automatically.
- Not in this step: deductions for damaged or used parts (Wertersatz, §357a BGB;
  needs the lawyer's wording), return labels and return shipping costs.
