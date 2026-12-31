"""Synthetic examples for the source-pattern detector, not deployable views."""
from django.utils.safestring import mark_safe
from django.views.decorators.csrf import csrf_exempt

@csrf_exempt
def preview(request):
    return mark_safe(request.POST.get("body", ""))
