from django.conf import settings
from django.db import models
from django.utils import timezone


class ImportBatch(models.Model):
    """One uploaded link list: its exact content, its dry run result and what a commit did."""

    class Mode(models.TextChoices):
        DRY_RUN = "dry_run", "Dry run"
        COMMIT = "commit", "Commit"

    class Outcome(models.TextChoices):
        CLEAN = "clean", "No errors"
        HAS_ERRORS = "has_errors", "Has errors"
        COMMITTED = "committed", "Committed"

    created_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    file_name = models.CharField(max_length=255)
    sha256 = models.CharField(max_length=64)
    content = models.TextField()
    mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.DRY_RUN)
    outcome = models.CharField(max_length=12, choices=Outcome.choices, default=Outcome.CLEAN)
    row_count = models.PositiveIntegerField(default=0)
    valid_count = models.PositiveIntegerField(default=0)
    created_count = models.PositiveIntegerField(default=0)
    unchanged_count = models.PositiveIntegerField(default=0)
    error_count = models.PositiveIntegerField(default=0)
    errors = models.JSONField(default=list, blank=True)
    reason = models.TextField(blank=True)
    committed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"Import #{self.pk} {self.file_name} ({self.get_outcome_display()})"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            stored = type(self).objects.filter(pk=self.pk).values_list("outcome", flat=True).first()
            if stored == self.Outcome.COMMITTED:
                raise ValueError("A committed import cannot be changed.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Import records are never deleted.")

    @property
    def can_commit(self) -> bool:
        return self.mode == self.Mode.DRY_RUN and self.outcome == self.Outcome.CLEAN
