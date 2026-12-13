from django.http import FileResponse, Http404
from django.views.decorators.http import require_GET

from orders.services import find_order_by_code

from .services import invoice_in_force


@require_GET
def guest_invoice(request, number):
    """The invoice PDF for the guest, with the same codes as the order page."""
    order = find_order_by_code(number, request.GET.get("code", ""))
    if order is None:
        raise Http404
    inv = invoice_in_force(order)
    if inv is None:
        raise Http404
    response = FileResponse(
        inv.pdf.open("rb"), content_type="application/pdf", filename=f"Rechnung-{inv.number}.pdf"
    )
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Cache-Control"] = "private, no-store"
    return response
