from django.apps import AppConfig


class CatalogConfig(AppConfig):
    name = "apps.catalog"
    label = "catalog"
    verbose_name = "Catalog"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from django.db.models.signals import post_save, pre_save
        from simple_history.models import HistoricalChanges

        from .history import forget_change_reason, require_change_reason

        for model in self.get_models():
            if issubclass(model, HistoricalChanges):
                continue
            pre_save.connect(require_change_reason, sender=model, dispatch_uid=f"reason-{model}")
            # Connected after simple-history's own post_save handler, so the history row is
            # written with the reason before the reason is forgotten.
            post_save.connect(forget_change_reason, sender=model, dispatch_uid=f"forget-{model}")
