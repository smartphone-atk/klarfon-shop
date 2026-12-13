from django.contrib import admin

from .models import AuditLog
from .services import record, snapshot


class AuditedAdminMixin:
    """Log every add and change made through this admin, including audited inlines.

    Django admin already wraps the save in a transaction, so the log entry and the
    change commit or roll back together.
    """

    audited_inline_models = ()

    def save_model(self, request, obj, form, change):
        model = type(obj)
        before = snapshot(model.objects.get(pk=obj.pk)) if change else None
        super().save_model(request, obj, form, change)
        name = model._meta.model_name
        record(
            f"{name}.{'change' if change else 'add'}",
            obj,
            before=before,
            after=snapshot(obj),
            actor=request.user,
        )

    def save_formset(self, request, form, formset, change):
        model = formset.model
        if model not in self.audited_inline_models:
            return super().save_formset(request, form, formset, change)
        befores = {
            f.instance.pk: snapshot(model.objects.get(pk=f.instance.pk))
            for f in formset.initial_forms
            if f.instance.pk and f.has_changed()
        }
        super().save_formset(request, form, formset, change)
        name = model._meta.model_name
        for obj, _fields in formset.changed_objects:
            record(
                f"{name}.change",
                obj,
                before=befores.get(obj.pk),
                after=snapshot(obj),
                actor=request.user,
            )
        for obj in formset.new_objects:
            record(f"{name}.add", obj, after=snapshot(obj), actor=request.user)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ["at", "action", "object_id", "actor_label"]
    list_filter = ["action", "actor_label"]
    search_fields = ["object_id"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
