from django.contrib.auth import SESSION_KEY, get_user_model, logout


class RejectInactiveUserMiddleware:
    """Flush sessions for accounts that were disabled after they signed in."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if user.is_authenticated and not user.is_active:
            logout(request)
        elif request.session.get(SESSION_KEY):
            # ModelBackend already returns AnonymousUser for inactive accounts.
            # Check the session key directly as well so it is flushed rather
            # than becoming valid again if the account is later re-enabled.
            user_model = get_user_model()
            if user_model._default_manager.filter(
                pk=request.session.get(SESSION_KEY), is_active=False
            ).exists():
                logout(request)
        return self.get_response(request)
