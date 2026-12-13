# 0034 Repair request form on /reparatur

Date: 2026-12-13
Status: accepted

## Context

/reparatur was a placeholder text page. Customers need a clear way to order a repair:
choose the device and the damage, get a cost estimate, then send the device in.

## Decision

- Five steps on one page: device, repair (multiple choice), device data (IMEI, screen
  lock with code or pattern, liability notice), shipping (post or shop), contact with a
  summary and the privacy consent. Above the form, the four steps of the whole repair.
- Device list from /api/v1/brands/, plus "other device" and "other model" as free text.
- POST /api/v1/reparatur/ checks every field (server/wix/repair.ts) and sends one
  submission to the existing Wix form "Reparaturanfrage" of the sp-atk.de site, which
  stores it and emails the owner. A hidden honeypot field stops simple bots.
- The email address is required: the cost estimate goes there.
- Product pages link to the form with the part, device and repair type filled in.
- New package @wix/auto_sdk_forms_submissions 1.0.182 (createSubmission checked
  against its type definitions on 2026-12-13).

## Consequences

- No payment in the form: the customer pays after accepting the cost estimate.
- Lock codes travel to the Wix form like in the sp-atk.de flow; only staff with Wix
  access can read them.
