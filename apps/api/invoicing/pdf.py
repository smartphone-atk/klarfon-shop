"""Invoice PDF. Plain layout with the built-in Helvetica (covers umlauts and €)."""

from io import BytesIO

from django.utils import timezone
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas

from pricing.money import format_eur

LEFT, RIGHT = 20 * mm, A4[0] - 20 * mm
COLS = {
    "pos": LEFT,
    "qty": LEFT + 10 * mm,
    "title": LEFT + 25 * mm,
    "unit": RIGHT - 62 * mm,
    "vat": RIGHT - 30 * mm,
    "total": RIGHT,
}


def _rate(bp):
    return f"{bp / 100:g} %".replace(".", ",")


def render_invoice_pdf(inv):
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4, pageCompression=0)
    c.setTitle(f"{inv.get_kind_display()} {inv.number}")
    s, b = inv.seller, inv.buyer
    y = A4[1] - 20 * mm

    c.setFont("Helvetica-Bold", 14)
    c.drawString(LEFT, y, s["legal_name"])
    c.setFont("Helvetica", 9)
    y -= 5 * mm
    c.drawString(LEFT, y, f"{s['street']} · {s['postal_code']} {s['city']}")

    y -= 18 * mm
    c.setFont("Helvetica", 10)
    addr = b.get("address") or {}
    for line in [
        b.get("name"),
        addr.get("line1"),
        addr.get("line2"),
        " ".join(p for p in [addr.get("postal_code"), addr.get("city")] if p),
        addr.get("country"),
    ]:
        if line:
            c.drawString(LEFT, y, line)
            y -= 5 * mm

    y -= 10 * mm
    c.setFont("Helvetica-Bold", 13)
    c.drawString(LEFT, y, f"{inv.get_kind_display()} {inv.number}")
    c.setFont("Helvetica", 10)
    issued = timezone.localtime(inv.issued_at).strftime("%d.%m.%Y")
    c.drawRightString(RIGHT, y, f"Rechnungsdatum: {issued}")
    y -= 6 * mm
    c.drawString(LEFT, y, f"Bestellnummer: {inv.order.number}")
    y -= 5 * mm
    c.drawString(LEFT, y, inv.delivery_note)
    if inv.cancels_id:
        y -= 5 * mm
        c.drawString(LEFT, y, f"Storno zu Rechnung {inv.cancels.number}. {inv.reason}")

    y -= 10 * mm
    c.setFont("Helvetica-Bold", 9)
    for key, label in [("pos", "Pos."), ("qty", "Menge"), ("title", "Bezeichnung")]:
        c.drawString(COLS[key], y, label)
    c.drawRightString(COLS["unit"], y, "Einzelpreis brutto")
    c.drawRightString(COLS["vat"], y, "USt.")
    c.drawRightString(COLS["total"], y, "Gesamt brutto")
    y -= 2 * mm
    c.line(LEFT, y, RIGHT, y)
    c.setFont("Helvetica", 9)

    for i, line in enumerate(inv.lines, start=1):
        wrapped = simpleSplit(line["title"], "Helvetica", 9, COLS["unit"] - COLS["title"] - 30 * mm)
        if y - 5 * mm * len(wrapped) < 40 * mm:
            c.showPage()
            c.setFont("Helvetica", 9)
            y = A4[1] - 20 * mm
        y -= 5 * mm
        c.drawString(COLS["pos"], y, str(i))
        c.drawString(COLS["qty"], y, str(line["qty"]))
        c.drawRightString(COLS["unit"], y, format_eur(line["unit_gross_cents"]))
        c.drawRightString(COLS["vat"], y, _rate(line["vat_rate_bp"]))
        c.drawRightString(COLS["total"], y, format_eur(line["line_gross_cents"]))
        for j, text in enumerate(wrapped):
            if j:
                y -= 4 * mm
            c.drawString(COLS["title"], y, text)

    y -= 4 * mm
    c.line(LEFT, y, RIGHT, y)
    y -= 6 * mm
    c.drawRightString(COLS["vat"], y, "Summe netto")
    c.drawRightString(COLS["total"], y, format_eur(inv.net_cents))
    for row in inv.vat_breakdown:
        y -= 5 * mm
        c.drawRightString(
            COLS["vat"], y, f"USt. {_rate(row['rate_bp'])} auf {format_eur(row['net_cents'])}"
        )
        c.drawRightString(COLS["total"], y, format_eur(row["vat_cents"]))
    y -= 6 * mm
    c.setFont("Helvetica-Bold", 10)
    c.drawRightString(COLS["vat"], y, "Gesamtbetrag")
    c.drawRightString(COLS["total"], y, format_eur(inv.gross_cents))
    if inv.kind == "invoice":
        c.setFont("Helvetica", 9)
        y -= 8 * mm
        c.drawString(LEFT, y, "Bereits bezahlt über Stripe. Vielen Dank für Ihren Einkauf.")

    c.setFont("Helvetica", 7.5)
    footer = [
        p
        for p in [
            s["legal_name"],
            f"{s['street']}, {s['postal_code']} {s['city']}",
            f"Steuernummer {s['tax_number']}" if s.get("tax_number") else "",
            f"USt-IdNr. {s['vat_id']}" if s.get("vat_id") else "",
            s.get("register_info"),
            f"Geschäftsführung: {s['managing_directors']}" if s.get("managing_directors") else "",
            s.get("email"),
        ]
        if p
    ]
    c.drawString(LEFT, 15 * mm, " · ".join(footer)[:180])
    c.save()
    return buf.getvalue()
