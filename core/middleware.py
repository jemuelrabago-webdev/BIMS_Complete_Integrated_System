
from django.utils.cache import add_never_cache_headers


class NoCacheAuthenticatedPagesMiddleware:
    """
    Prevent authenticated pages from being stored in browser caches.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        # Apply no-cache headers to every response, including logout
        # responses, so behavior does not depend on request.user.
        add_never_cache_headers(response)

        return response
