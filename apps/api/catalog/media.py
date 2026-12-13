import mimetypes

from django.core.exceptions import SuspiciousOperation
from django.http import FileResponse, Http404
from django.views.decorators.http import require_GET

from .storage import get_public_storage


@require_GET
def public_media(request, path):
    """Serve product images only. Anything outside the public storage is a 404."""
    ctype = mimetypes.guess_type(path)[0] or ""
    if not ctype.startswith("image/"):
        raise Http404
    storage = get_public_storage()
    try:
        if not storage.exists(path):
            raise Http404
        fh = storage.open(path, "rb")
    except (SuspiciousOperation, ValueError):  # "../" tricks
        raise Http404 from None
    response = FileResponse(fh, content_type=ctype)
    response["Cache-Control"] = "public, max-age=604800"
    response["X-Content-Type-Options"] = "nosniff"
    return response
