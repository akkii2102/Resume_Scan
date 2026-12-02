"""
ResumeScan AI — Tenant Middleware
Attaches the authenticated user's Client (tenant) to the request object.
Ensures strict multi-tenant boundary.
"""

class TenantMiddleware:
    """
    Inspects incoming requests and binds the tenant (Client instance)
    to request.tenant based strictly on the authenticated session.
    Never relies on user-supplied URL/header/GET/POST tenant IDs.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if hasattr(request, 'user') and request.user.is_authenticated:
            request.tenant = getattr(request.user, 'client', None)
        else:
            request.tenant = None

        response = self.get_response(request)
        return response
