from django import forms

MAX_BYTES = 10 * 1024 * 1024


class UploadForm(forms.Form):
    file = forms.FileField(label="Link list (CSV)")

    def clean_file(self):
        upload = self.cleaned_data["file"]
        if upload.size > MAX_BYTES:
            raise forms.ValidationError("The file is larger than 10 MB.")
        if not upload.name.lower().endswith(".csv"):
            raise forms.ValidationError("Upload a .csv file (Excel: Save As → CSV UTF-8).")
        return upload


class CommitForm(forms.Form):
    reason = forms.CharField(
        max_length=200,
        label="Reason",
        help_text="Recorded in the history of every link this import creates.",
    )
