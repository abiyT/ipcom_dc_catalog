from django import forms
from django.contrib.auth.forms import PasswordChangeForm, SetPasswordForm

from .models import User
from .services import normalise_username


class SignInForm(forms.Form):
    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(
            attrs={"autocomplete": "username", "autofocus": True, "autocapitalize": "none"}
        ),
    )
    password = forms.CharField(
        strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "current-password"})
    )


class _NewPasswordLabels:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["new_password1"].label = "New password"
        self.fields["new_password1"].help_text = ""
        self.fields["new_password1"].widget.attrs["data-password-checklist"] = "new-password-rules"
        self.fields["new_password2"].label = "Repeat new password"


class FirstPasswordForm(_NewPasswordLabels, SetPasswordForm):
    """Replace a temporary password (WF-01 State B); no old password asked."""


class ChangeOwnPasswordForm(_NewPasswordLabels, PasswordChangeForm):
    """Change your own password from the account menu."""


class CreateUserForm(forms.Form):
    full_name = forms.CharField(max_length=150, label="Full name")
    username = forms.CharField(
        max_length=150,
        help_text="Letters, digits and . _ - only. Stored in lower case.",
        widget=forms.TextInput(attrs={"autocapitalize": "none"}),
    )
    role = forms.ChoiceField(choices=User.Role.choices, initial=User.Role.VIEWER)

    def clean_username(self):
        username = normalise_username(self.cleaned_data["username"])
        User.username_validator(username)
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("A user with this username already exists.")
        return username


class RoleForm(forms.Form):
    role = forms.ChoiceField(choices=User.Role.choices)
