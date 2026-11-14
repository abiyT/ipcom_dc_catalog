from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.accounts.decorators import admin_required

from . import services
from .fileformat import FileError, template_csv
from .forms import CommitForm, UploadForm
from .models import ImportBatch


@admin_required
@never_cache
@require_http_methods(["GET", "POST"])
def upload(request):
    form = UploadForm(request.POST or None, request.FILES or None)
    file_error = ""
    if request.method == "POST" and form.is_valid():
        upload = form.cleaned_data["file"]
        try:
            batch = services.create_batch(
                file_name=upload.name, data=upload.read(), user=request.user
            )
        except FileError as exc:
            file_error = str(exc)
        else:
            return redirect("imports:batch", pk=batch.pk)
    return render(
        request,
        "imports/upload.html",
        {"form": form, "file_error": file_error, "recent": ImportBatch.objects.all()[:5]},
        status=400 if file_error else 200,
    )


@admin_required
@never_cache
@require_safe
def batch(request, pk):
    item = get_object_or_404(ImportBatch, pk=pk)
    return render(request, "imports/batch.html", {"batch": item, "form": CommitForm()})


@admin_required
@require_POST
def commit(request, pk):
    item = get_object_or_404(ImportBatch, pk=pk)
    form = CommitForm(request.POST)
    if not item.can_commit:
        return render(
            request,
            "imports/batch.html",
            {"batch": item, "form": form, "commit_error": "This import cannot be committed."},
            status=400,
        )
    if not form.is_valid():
        return render(request, "imports/batch.html", {"batch": item, "form": form}, status=400)
    services.run(item, commit=True, reason=form.cleaned_data["reason"], user=request.user)
    if item.error_count:
        return render(
            request,
            "imports/batch.html",
            {
                "batch": item,
                "form": form,
                "commit_error": "The catalog changed since the dry run. Nothing was saved.",
            },
            status=409,
        )
    return redirect("imports:batch", pk=item.pk)


@admin_required
@require_safe
def template(request):
    response = HttpResponse(template_csv(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="link-import-template.csv"'
    return response
