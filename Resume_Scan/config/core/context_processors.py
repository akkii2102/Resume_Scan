"""
ResumeScan AI — Core Context Processors
Injects tenant context and feature configuration into template contexts.
"""
from core.decorators import is_platform_superuser


def tenant_context(request):
    """
    Exposes tenant and recruiter user details cleanly to all templates.
    """
    tenant = getattr(request, 'tenant', None)
    context = {
        'tenant': tenant,
        'client': tenant,
        'is_platform_admin': is_platform_superuser(request.user),
    }
    return context
