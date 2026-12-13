from django.db import models
from django.db.models import Max
from django.utils import timezone

from .render import render_text


class LegalPage(models.Model):
    class Slug(models.TextChoices):
        IMPRESSUM = "impressum", "Impressum"
        AGB = "agb", "AGB"
        WIDERRUF = "widerruf", "Widerrufsbelehrung"
        DATENSCHUTZ = "datenschutz", "Datenschutzerklärung"
        VERSAND = "versand-und-zahlung", "Versand und Zahlung"
        QUALITAET = "qualitaetsbewertung", "Qualitätsbewertung (Methode)"
        REPARATUR = "reparatur", "Reparatur"
        UEBER_UNS = "ueber-uns", "Über uns"

    slug = models.SlugField(max_length=50, unique=True, choices=Slug.choices)

    def __str__(self):
        return self.get_slug_display()

    def current_version(self, at=None):
        at = at or timezone.now()
        return self.versions.filter(effective_from__lte=at).order_by("-number").first()


class LegalPageVersion(models.Model):
    """One published wording. Never edited: a change is a new version."""

    page = models.ForeignKey(LegalPage, on_delete=models.PROTECT, related_name="versions")
    number = models.PositiveIntegerField(editable=False)
    title = models.CharField(max_length=200)
    body = models.TextField(
        help_text='Text format: "## " heading, "- " list item, blank line '
        "between paragraphs. HTML is not allowed."
    )
    effective_from = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["page", "-number"]
        constraints = [
            models.UniqueConstraint(fields=["page", "number"], name="legalversion_number"),
        ]

    def __str__(self):
        return f"{self.page} v{self.number}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError("Published legal texts are never edited. Add a new version.")
        last = LegalPageVersion.objects.filter(page=self.page).aggregate(n=Max("number"))["n"]
        self.number = (last or 0) + 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Legal text versions are kept for the record.")

    @property
    def html(self):
        return render_text(self.body)


def current(slug, at=None):
    page = LegalPage.objects.filter(slug=slug).first()
    return page.current_version(at) if page else None
