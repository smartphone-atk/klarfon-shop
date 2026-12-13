# 0003 Money and VAT rounding

Status: provisional, needs the tax advisor. Date: 2026-10-27.

## Current behaviour (trial only)
- Amounts are integer cents. VAT rates are basis points stored on each order line.
- Prices are gross. For each line, net = gross / (1 + rate), rounded half up to a cent;
  VAT = gross - net. Order net and VAT are the sums of the line values.
- A database constraint enforces order gross = net + VAT.
- Purchase prices in percent are rounded half up per unit (ADR 0005).
- The helpers live in `apps/api/pricing/money.py`.

## Open question for the tax advisor
- Per line then sum (current), or per VAT rate on the order total?
