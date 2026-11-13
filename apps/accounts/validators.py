from django.core.exceptions import ValidationError


class NotCurrentPasswordValidator:
    """A new password must differ from the one the user has now (for example the temporary one)."""

    def validate(self, password, user=None):
        if user is not None and user.pk and user.check_password(password):
            raise ValidationError(
                "The new password must be different from your current password.",
                code="password_is_current",
            )

    def get_help_text(self):
        return "Your new password must be different from your current password."
