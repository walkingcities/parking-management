class PrivacyHeaders:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response["Cache-Control"] = "no-store, private"
        response["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; object-src 'none'; "
            "base-uri 'none'; form-action 'self'; frame-ancestors 'none'; "
            "script-src 'self'; style-src 'self'"
        )
        response["Permissions-Policy"] = "camera=(self), geolocation=(), microphone=()"
        response["X-Robots-Tag"] = "noindex, nofollow"
        return response
