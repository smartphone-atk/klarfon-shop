from rest_framework import serializers

from pricing.services import select_offer

from .models import Brand, DeviceModel, Part, PartImage, PartSpec
from .variants import quality_variants, related_parts


class BrandRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = ["slug", "name"]


class DeviceSerializer(serializers.ModelSerializer):
    brand = BrandRefSerializer()

    class Meta:
        model = DeviceModel
        fields = ["slug", "name", "brand"]


class ImageSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()
    alt = serializers.CharField(source="alt_de")
    variants = serializers.SerializerMethodField()

    class Meta:
        model = PartImage
        fields = ["url", "alt", "width", "height", "variants"]

    def get_url(self, img):
        return img.image.url

    def get_variants(self, img):
        storage = img.image.storage
        return [
            {"url": storage.url(v["name"]), "width": v["width"], "height": v["height"]}
            for v in img.variants
        ]


class SpecSerializer(serializers.ModelSerializer):
    label = serializers.CharField(source="label_de")
    value = serializers.CharField(source="value_de")

    class Meta:
        model = PartSpec
        fields = ["label", "value"]


class PublicOfferSerializer(serializers.Serializer):
    condition = serializers.CharField()
    quality_grade = serializers.IntegerField()
    warranty_months = serializers.IntegerField()
    in_stock = serializers.SerializerMethodField()

    def get_in_stock(self, offer):
        return offer.stock_qty > 0


def _offer(part):
    selected = select_offer(part, 1)
    return selected[0] if selected else None


class PartListSerializer(serializers.ModelSerializer):
    offer = serializers.SerializerMethodField()
    image = serializers.SerializerMethodField()

    class Meta:
        model = Part
        fields = ["slug", "title_de", "part_type", "sale_price_gross_cents", "offer", "image"]

    def get_image(self, part):
        first = part.images.first()
        return ImageSerializer(first).data if first else None

    def get_offer(self, part):
        offer = _offer(part)
        return (
            {"condition": offer.condition, "quality_grade": offer.quality_grade} if offer else None
        )


class PartDetailSerializer(serializers.ModelSerializer):
    offer = serializers.SerializerMethodField()
    devices = serializers.SerializerMethodField()
    images = ImageSerializer(many=True, read_only=True)
    variant_name = serializers.CharField(source="variant_name_de")
    specs = SpecSerializer(many=True, read_only=True)

    class Meta:
        model = Part
        fields = [
            "slug",
            "part_type",
            "ean",
            "title_de",
            "variant_name",
            "description_de",
            "manufacturer_name",
            "manufacturer_address",
            "eu_contact",
            "safety_info_de",
            "sale_price_gross_cents",
            "vat_rate_bp",
            "devices",
            "images",
            "offer",
            "specs",
            "updated_at",
        ]

    def to_representation(self, part):
        data = super().to_representation(part)
        siblings = quality_variants(part)
        variants = []
        for variant in siblings:
            offer = _offer(variant)
            if offer is None:
                continue
            variants.append(
                {
                    "slug": variant.slug,
                    "variant_name": variant.variant_name_de,
                    "sale_price_gross_cents": variant.sale_price_gross_cents,
                    "condition": offer.condition,
                    "quality_grade": offer.quality_grade,
                    "specs": SpecSerializer(variant.specs.all(), many=True).data,
                    "current": variant.pk == part.pk,
                }
            )
        # Best quality first; equal grades: the dearer part first.
        variants.sort(key=lambda v: (-v["quality_grade"], -v["sale_price_gross_cents"], v["slug"]))
        data["variants"] = variants
        related = related_parts(part, exclude=siblings)
        data["related"] = PartListSerializer(related, many=True).data
        return data

    def get_offer(self, part):
        offer = _offer(part)
        return PublicOfferSerializer(offer).data if offer else None

    def get_devices(self, part):
        devices = part.devices.select_related("brand").order_by("brand__name", "name")
        return DeviceSerializer(devices, many=True).data
