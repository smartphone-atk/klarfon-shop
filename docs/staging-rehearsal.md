# Staging rehearsal

A full run through the shop on staging, with Stripe in test mode, before going live.
Takes about two hours. Write the result of every step into the table at the end, and
open an issue for every step that does not behave as described.

Test card numbers are from Stripe's testing page (https://docs.stripe.com/testing,
read 2026-10-28). Expiry: any future date, e.g. 12/34. CVC: any three digits. Name and
address: anything in Germany.

## 0. Preparation

1. Staging runs the latest `main` (Render dashboard > `klarfon-staging-api` and
   `klarfon-staging-shop` > Events: last deploy is the newest commit).
2. Stripe dashboard in **test mode** > Webhooks > the staging endpoint lists these
   events: `checkout.session.completed`, `checkout.session.async_payment_succeeded`,
   `checkout.session.async_payment_failed`, `checkout.session.expired`,
   `refund.updated`, `refund.failed`.
3. Email: staging sends real emails (`EMAIL_URL`). Use addresses you can read. Most
   providers deliver `you+kunde1@…` to `you@…`, which keeps the runs apart.
4. Admin (staging): Seller Profile filled in, all legal texts published.
   Two merchants with your own addresses (`you+haendler-a@…`, `you+haendler-b@…`),
   each with a default purchase price. At least two parts with stock, one per
   merchant. Shipping fee set (e.g. 4,90 €). Fulfilment policy: 12 h reminder, 24 h
   deadline (the defaults).
5. In the Render shell of `klarfon-staging-api`:
   ```sh
   python manage.py preflight --for staging
   ```
   No FAIL lines. WARN lines are fine on staging if you know why they are there.

Order states in the admin: Zahlung offen, Bezahlt, Abgeschlossen, Storniert.
Shipment states: Wartet auf Bestätigung, Bestätigt, Versendet, Abgelehnt, Frist
abgelaufen.

## 1. A normal order

1. Open `https://staging.klarfon.de`, find a part of merchant A through brand and
   device, put it into the cart, go to the checkout.
2. On Stripe's page (German) pay with `4242 4242 4242 4242`.
3. Expected:
   - you land on the order page; it shows the order as paid;
   - email to the customer: "Ihre Bestellung KF-… bei Klarfon", with the invoice PDF
     and the AGB and Widerrufsbelehrung in force;
   - email to merchant A: "Neuer Auftrag KF-… von Klarfon" with a link;
   - admin: order "Bezahlt", one shipment "Wartet auf Bestätigung", invoice issued;
     Stripe dashboard: the payment with the order number in its metadata.
4. Open the merchant link. Click "Auftrag bestätigen". Then enter carrier and
   tracking number and click "Als versendet melden".
5. Expected: email to the customer "Ihre Bestellung KF-…: Sendung 1 von 1 ist
   unterwegs" with carrier and number; order "Abgeschlossen".
6. On the order page download the invoice. Check: the seller data, the line, the
   shipping, VAT, the number (RE-…).
7. Open the merchant link again: it says the order is finished, no buttons.

## 2. Two merchants in one order

1. One part of merchant A and one of merchant B in one cart; pay with `4242…`.
2. Expected: one invoice, two merchant emails (each merchant sees only its own part
   and no price of the other), two shipments in the admin.
3. Merchant A ships. Expected: shipment email "Sendung 1 von 2"; order stays
   "Bezahlt". Merchant B ships. Expected: "Sendung 2 von 2"; order "Abgeschlossen".

## 3. Payment problems

| Card | Expected |
| --- | --- |
| `4000 0027 6000 3184`, complete the test authentication | paid as in step 1 |
| same card, **fail** the test authentication | Stripe shows an error, no order email, order stays "Zahlung offen" |
| `4000 0084 0000 1629` (authentication, then declined) | as above |
| `4000 0000 0000 0002` (declined) | as above |
| `4000 0000 0000 9995` (insufficient funds) | as above |

Then click "back" on Stripe's page: you land in the cart, the parts are still in it.
A checkout that is not paid expires after 24 hours (Stripe's default); the next day
the order is "Storniert" and nothing was sent to a merchant.

If SEPA Direct Debit is switched on in the Stripe dashboard, also try IBAN
`DE08 3704 0044 0532 0130 03` (succeeds after at least three minutes). Expected:
order "Zahlung offen" first, then "Bezahlt" with the usual emails. IBAN
`DE78 3704 0044 0532 0130 04` fails after at least three minutes: order "Storniert",
no merchant email.

## 4. Merchant rejects

1. New order (`4242…`). In the merchant link click "Auftrag ablehnen" with a reason.
2. Expected: team alert "[Klarfon] Auftrag KF-…: abgelehnt von …"; shipment
   "Abgelehnt".
3. Admin > the order > "Erstatten": pick the line, reason, submit.
4. Expected: refund "Erstattet" (card refunds in test mode go through at once);
   email "Erstattung zu Ihrer Bestellung KF-…" with the cancellation invoice;
   because nothing is left, the order is "Storniert". The order page shows
   "Erstattet". Stripe dashboard: the refund on the payment.

## 5. Merchant does not answer

The deadline job does not run on staging by itself (no cron jobs there).

1. New order (`4242…`). Admin > Fulfilment policy: reminder after **0** hours, deadline
   **24**. Render shell: `python manage.py process_fulfilment_deadlines`.
2. Expected: "reminded: 1"; merchant email "Erinnerung: Auftrag KF-…" with a new
   link. The link from the first email still works too.
3. Fulfilment policy: deadline **0** hours. Run the command again.
4. Expected: "timed_out: 1"; team alert "keine Rückmeldung von …"; shipment "Frist
   abgelaufen"; the merchant link no longer offers buttons. Refund it as in step 4.
5. **Set the policy back to 12 and 24 hours.**

## 6. A return after delivery (partial refund)

1. Order of two different parts from one merchant (or two of the same part), paid
   with `4242…`, confirmed and shipped as in step 1.
2. Admin > "Erstatten": one of the two, without shipping.
3. Expected: email with the cancellation invoice and a **new invoice** for what is
   kept; the order stays "Abgeschlossen"; the order page shows the refunded amount
   and its invoice link now downloads the new invoice. Admin > Invoices: original,
   cancellation and the new invoice for this order.
4. Refund the rest with shipping. Expected: one more cancellation, no new invoice;
   the order stays "Abgeschlossen" (it was delivered) and shows the full refund.

## 7. Refunds that take time or fail

1. Pay an order with `4000 0000 0000 7726`. Ship it, refund it in the admin.
2. Expected: refund "Wird erstattet" first; a little later Stripe sends
   `refund.updated` and it turns "Erstattet", the refund email goes out.
3. Pay an order with `4000 0000 0000 5126`. Ship it, refund it.
4. Expected: refund "Erstattet" first, then Stripe sends `refund.failed` (ADR 0026):
   - refund "Manuell zu erstatten" with Stripe's reason;
   - team alert "Erstattung für KF-… manuell erstatten";
   - customer email "Ihre Erstattung zu Bestellung KF-…" (once);
   - cancellation, new invoice and order status stay as they were;
   - "Offene Vorgänge" lists it under "Manuell zu erstatten".
5. Admin > the refund > "Manuell erstattet": date, way, reference. Expected: status
   "Manuell erstattet"; it leaves "Offene Vorgänge".

## 8. Withdrawal form

1. Open `https://staging.klarfon.de/widerruf-erklaeren`, fill in an order number
   from above and send.
2. Expected: the page confirms the receipt; email "Eingangsbestätigung Ihres
   Widerrufs WR-…" with the content of the declaration. Admin: the declaration is
   listed with its time of receipt and "Erstatten bis" (14 days); "Offene Vorgänge"
   lists it under "Widerruf ohne Rücksendung".

## 8a. Return after the withdrawal (ADR 0027)

Use an order from step 1 or 2 whose parts were shipped.

1. Admin > Rücksendungs-Einstellung: Klarfon's return address filled in. Set merchant
   A to "An den Händler" with its own return address; leave merchant B on "Standard".
2. Admin > the withdrawal (linked to that order) > "Rücksendung anlegen": take all
   parts.
3. Expected:
   - one return per shipment, A's to the merchant, B's to Klarfon;
   - customer email "Rücksendung zu Ihrem Widerruf WR-…" with each package and
     address;
   - merchant A's email has a link to confirm receipt; merchant B's email is
     information only;
   - "Offene Vorgänge": "Rücksendung unterwegs".
4. Open merchant A's link on a phone and click "Ware erhalten". For B, note a
   tracking number in the admin ("Nachweis erfassen").
5. Expected: both under "Rücksendung erhalten oder nachgewiesen".
6. "Erstatten" on each return. Expected:
   - refund email with cancellation invoice;
   - the order stays "Abgeschlossen" (it was delivered) and shows the refunded amount;
   - the withdrawal is marked handled and leaves "Offene Vorgänge".
7. Merchant A's link again: "Eingang gemeldet", no button.

## 9. Robustness

1. Stripe dashboard > Webhooks > the endpoint > pick an event of step 1 > "Resend".
   Expected: answered with 200, nothing happens twice (no second email, no second
   invoice).
2. Open an order page link with a wrong code (`?code=x`): "Diese Bestellung wurde
   nicht gefunden…", no order data.
3. Open `https://staging.klarfon.de/teile/gibt-es-nicht`: "Seite nicht gefunden"
   with status 404.
4. Admin start page > "Offene Vorgänge": the orders of steps 4 and 5 appear while
   they wait for the refund, and disappear once refunded.
5. Look at Sentry (environment "staging"): new issues from the rehearsal? Each one is
   either explained or becomes an issue.

## 10. Clean up

Staging data is test data and can stay. Before production, nothing is copied from
staging.

## Results

| Step | Date | Result | Issue |
| --- | --- | --- | --- |
| 0 Preparation, preflight | | | |
| 1 Normal order | | | |
| 2 Two merchants | | | |
| 3 Payment problems | | | |
| 4 Merchant rejects | | | |
| 5 No answer, reminder, deadline | | | |
| 6 Partial refund | | | |
| 7 Slow and failing refund | | | |
| 8 Withdrawal | | | |
| 8a Return after withdrawal | | | |
| 9 Robustness | | | |
