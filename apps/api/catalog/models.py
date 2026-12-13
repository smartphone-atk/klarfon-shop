import os

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import models, transaction
from django.db.models import Q
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .gtin import validate_gtin
from .storage import get_public_storage


class Merchant(models.Model):
    class VatStatus(models.TextChoices):
        REGULAR = "regular", "Regelbesteuerung"
        KLEINUNTERNEHMER = "kleinunternehmer", "Kleinunternehmer"

    name = models.CharField(max_length=200)
    contact_email = models.EmailField()
    vat_status = models.CharField(
        max_length=20, choices=VatStatus.choices, default=VatStatus.REGULAR
    )
    vat_id = models.CharField(max_length=30, blank=True)
    lucid_number = models.CharField(max_length=50, blank=True)
    active = models.BooleanField(default=True)

    # Where customers send withdrawn parts back (ADR 0027).
    class ReturnTo(models.TextChoices):
        DEFAULT = "default", "Standard (Rücksendungs-Einstellung)"
        MERCHANT = "merchant", "An den Händler"
        KLARFON = "klarfon", "An Klarfon"

    return_to = models.CharField(
        "Rücksendung an", max_length=10, choices=ReturnTo.choices, default=ReturnTo.DEFAULT
    )
    return_address = models.TextField(
        "Rücksendeadresse",
        blank=True,
        help_text="Name, Straße, PLZ und Ort, eine Angabe pro Zeile. Nötig, wenn Rücksendungen "
        "an diesen Händler gehen.",
    )
    # Merchant contract: is a returned part deducted from the payout (ADR 0025)?
    returns_deducted = models.BooleanField(
        "Rücksendungen abziehen",
        default=True,
        help_text="Erstattete Rücksendungen werden in dem Monat abgezogen, in dem die "
        "Erstattung durchging.",
    )

    def __str__(self):
        return self.name


class Brand(models.Model):
    """Device brand a part fits, e.g. Apple. Used only to describe compatibility."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class DeviceModel(models.Model):
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, related_name="models")
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100)

    class Meta:
        ordering = ["brand__name", "name"]
        constraints = [
            models.UniqueConstraint(fields=["brand", "slug"], name="devicemodel_slug_per_brand"),
        ]

    def __str__(self):
        return f"{self.brand} {self.name}"


class PartType(models.TextChoices):
    # Keys are stable identifiers; the storefront translates the labels.
    DISPLAY = "display", "Display"
    BACK_COVER = "back_cover", "Rückseite"
    CHARGING_PORT = "charging_port", "Ladebuchse"
    CAMERA = "camera", "Kamera"
    SPEAKER = "speaker", "Lautsprecher"
    MICROPHONE = "microphone", "Mikrofon"
    BUTTONS = "buttons", "Tasten"
    HOUSING = "housing", "Gehäuse"
    OTHER = "other", "Sonstiges"


class Part(models.Model):
    slug = models.SlugField(max_length=200, unique=True)
    devices = models.ManyToManyField(DeviceModel, blank=True, related_name="parts")
    part_type = models.CharField(max_length=30, choices=PartType.choices)
    ean = models.CharField(max_length=14, blank=True, validators=[validate_gtin])
    title_de = models.CharField(max_length=300)
    variant_name_de = models.CharField(
        max_length=60,
        blank=True,
        help_text="Kurzname für die Qualitätsauswahl, z. B. „OEM Soft-OLED“. Leer = Zustand.",
    )
    description_de = models.TextField(blank=True)
    # GPSR data shown on every product page.
    manufacturer_name = models.CharField(max_length=200, blank=True)
    manufacturer_address = models.TextField(blank=True)
    eu_contact = models.TextField(blank=True)
    safety_info_de = models.TextField(blank=True)
    sale_price_gross_cents = models.PositiveIntegerField()
    vat_rate_bp = models.PositiveIntegerField(help_text="VAT rate in basis points, 1900 = 19 %")
    active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title_de

    def save(self, *args, **kwargs):
        """Keep the previous slug as an alias so old links can redirect (301)."""
        with transaction.atomic():
            others = PartSlugAlias.objects.filter(slug=self.slug)
            if self.pk:
                others = others.exclude(part_id=self.pk)
            if others.exists():
                raise ValidationError({"slug": "This slug still redirects to another part."})
            if self.pk:
                old = Part.objects.filter(pk=self.pk).values_list("slug", flat=True).first()
                if old and old != self.slug:
                    PartSlugAlias.objects.get_or_create(slug=old, defaults={"part": self})
            super().save(*args, **kwargs)
            PartSlugAlias.objects.filter(part=self, slug=self.slug).delete()

    def clean(self):
        super().clean()
        taken = PartSlugAlias.objects.filter(slug=self.slug)
        if self.pk:
            taken = taken.exclude(part_id=self.pk)
        if taken.exists():
            raise ValidationError({"slug": "This slug still redirects to another part."})


class PartSpec(models.Model):
    """One row of a part's technical data ("Panel: Soft-OLED"). Rows with the same
    label line up in the comparison of quality variants."""

    part = models.ForeignKey(Part, on_delete=models.CASCADE, related_name="specs")
    label_de = models.CharField(max_length=80)
    value_de = models.CharField(max_length=200)
    position = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["position", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["part", "label_de"], name="partspec_label_once")
        ]

    def __str__(self):
        return f"{self.label_de}: {self.value_de}"


class PartSlugAlias(models.Model):
    """A former slug of a part. Requests for it redirect to the current slug."""

    slug = models.SlugField(max_length=200, unique=True)
    part = models.ForeignKey(Part, on_delete=models.CASCADE, related_name="slug_aliases")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "part slug aliases"

    def __str__(self):
        return f"{self.slug} -> {self.part.slug}"


NEW_GOODS_WARRANTY_MONTHS = 24
USED_GOODS_WARRANTY_MONTHS = 12


class Offer(models.Model):
    class Condition(models.TextChoices):
        ORIGINAL = "original", "Original"
        REFURBISHED = "refurbished", "Refurbished"
        AFTERMARKET = "aftermarket", "Nachbau"

    part = models.ForeignKey(Part, on_delete=models.PROTECT, related_name="offers")
    merchant = models.ForeignKey(Merchant, on_delete=models.PROTECT, related_name="offers")
    merchant_sku = models.CharField(max_length=100)
    stock_qty = models.PositiveIntegerField(default=0)
    condition = models.CharField(max_length=20, choices=Condition.choices)
    quality_grade = models.PositiveSmallIntegerField()
    # Legal minimum for consumers: 24 months for new goods, 12 for used parts (the
    # shorter term needs the customer's express, separate agreement). ADR 0019.
    warranty_months = models.PositiveSmallIntegerField(default=NEW_GOODS_WARRANTY_MONTHS)
    priority = models.IntegerField(default=0)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(quality_grade__gte=1, quality_grade__lte=5),
                name="offer_quality_grade_1_to_5",
            ),
            models.UniqueConstraint(
                fields=["part", "merchant"], name="offer_one_per_part_merchant"
            ),
            models.CheckConstraint(
                condition=Q(warranty_months__gte=NEW_GOODS_WARRANTY_MONTHS)
                | Q(condition="refurbished", warranty_months__gte=USED_GOODS_WARRANTY_MONTHS),
                name="offer_legal_minimum_warranty",
            ),
        ]

    def __str__(self):
        return f"{self.part} @ {self.merchant}"

    def clean(self):
        super().clean()
        used = self.condition == self.Condition.REFURBISHED
        minimum = USED_GOODS_WARRANTY_MONTHS if used else NEW_GOODS_WARRANTY_MONTHS
        if self.warranty_months is not None and self.warranty_months < minimum:
            raise ValidationError(
                {"warranty_months": f"Mindestens {minimum} Monate für diesen Zustand."}
            )


MIN_IMAGE_EDGE = 500  # Google Merchant Center minimum from 31 Jan 2027


def _validate_image_size(image):
    from PIL import Image as PILImage

    image.seek(0)
    with PILImage.open(image) as img:
        width, height = img.size
    image.seek(0)
    if width < MIN_IMAGE_EDGE or height < MIN_IMAGE_EDGE:
        raise ValidationError(
            f"Bild ist {width}×{height} px. Mindestens {MIN_IMAGE_EDGE}×{MIN_IMAGE_EDGE} px."
        )


class PartImage(models.Model):
    """Product photo. Public: shown in the shop and sent to Merchant Center."""

    part = models.ForeignKey(Part, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(
        upload_to="parts/",
        storage=get_public_storage,
        width_field="width",
        height_field="height",
        validators=[_validate_image_size],
    )
    width = models.PositiveIntegerField(editable=False, default=0)
    height = models.PositiveIntegerField(editable=False, default=0)
    alt_de = models.CharField(max_length=200, help_text="Bildbeschreibung (Barrierefreiheit)")
    position = models.PositiveSmallIntegerField(default=1)
    # Smaller WebP copies for srcset: [{"name", "width", "height", "source"}] (ADR 0015).
    variants = models.JSONField(default=list, blank=True, editable=False)

    class Meta:
        ordering = ["position", "pk"]

    def __str__(self):
        return f"{self.part} #{self.position}"

    def save(self, *args, **kwargs):
        if self.image and not getattr(self.image, "_committed", True):
            # A new upload: store it upright and without metadata (GPS, camera).
            from .images import clean_original

            self.image.seek(0)
            data, name = clean_original(self.image.read(), os.path.basename(self.image.name))
            self.image = ContentFile(data, name=name)
        super().save(*args, **kwargs)
        if self.variants_source != self.image.name:
            self.rebuild_variants()

    def clean_stored_original(self):
        """For photos stored before metadata removal existed (build_image_variants)."""
        from .images import clean_original

        storage = self.image.storage
        old = self.image.name
        with storage.open(old, "rb") as fh:
            data, name = clean_original(fh.read(), old)
        self.image = ContentFile(data, name=os.path.basename(name))
        self.save()
        storage.delete(old)

    @property
    def variants_source(self):
        return self.variants[0].get("source") if self.variants else None

    def rebuild_variants(self):
        from .images import build_variants, delete_variants

        storage = self.image.storage
        old = self.variants
        built = build_variants(storage, self.image.name)
        # Each copy remembers its original, so a new upload is detected on save.
        self.variants = [{**v, "source": self.image.name} for v in built]
        PartImage.objects.filter(pk=self.pk).update(variants=self.variants)
        delete_variants(storage, old)


@receiver(post_delete, sender=PartImage)
def _delete_image_files(sender, instance, **kwargs):
    """Remove the original and its copies, only once the delete is committed."""
    storage = instance.image.storage
    names = [instance.image.name, *(v["name"] for v in instance.variants)]

    def delete():
        for name in names:
            if name:
                storage.delete(name)

    transaction.on_commit(delete)
