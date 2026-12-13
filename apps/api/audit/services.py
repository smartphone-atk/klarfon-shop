from django.contrib.contenttypes.models import ContentType
from django.db.models import Model
from django.forms.models import model_to_dict

from .models import AuditLog


def snapshot(obj, fields=None):
    """Field values of a model instance, for before/after records. Many-to-many
    fields become lists of ids, so the snapshot can be stored as JSON."""
    data = model_to_dict(obj, fields=fields)
    for name, value in data.items():
        if isinstance(value, list) and all(isinstance(v, Model) for v in value):
            data[name] = sorted(v.pk for v in value)
    return data


def record(action, obj, *, before=None, after=None, actor=None, actor_label=None):
    """Write one audit entry. Call inside the transaction that makes the change."""
    if actor_label is None:
        actor_label = getattr(actor, "get_username", lambda: "system")() if actor else "system"
    return AuditLog.objects.create(
        action=action,
        content_type=ContentType.objects.get_for_model(obj),
        object_id=str(obj.pk),
        before=before,
        after=after,
        actor=actor,
        actor_label=actor_label,
    )
