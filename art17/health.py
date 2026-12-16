class HealthCheckMiddleware:
    """WSGI middleware answering /healthz (the Docker HEALTHCHECK) before the
    application: no database, no session, only "the app serves"."""

    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        if environ.get("PATH_INFO") == "/healthz":
            start_response(
                "200 OK",
                [("Content-Type", "text/plain"), ("Cache-Control", "no-store")],
            )
            return [b"ok"]
        return self.wsgi_app(environ, start_response)
