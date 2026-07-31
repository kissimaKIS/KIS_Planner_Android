from django.contrib.auth import get_user_model, login
from django.shortcuts import redirect
from django.urls import reverse
from .licence_utils import check_license

DEFAULT_USERNAME = "kis"


class LicenceMiddleware:
    """Vérifie si l'application est activée."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Chemins autorisés sans licence
        path = request.path
        allowed_paths = [
            reverse('activation'),
            reverse('htmx_verifier_activation'),
            '/static/',
            '/media/',
            '/admin/',  # Optionnel: laisser l'admin accessible pour debug
        ]

        # Si pas activé et pas sur un chemin autorisé -> Redirection
        if not check_license():
            is_allowed = any(path.startswith(p) for p in allowed_paths)
            if not is_allowed:
                return redirect('activation')

        return self.get_response(request)


class AutoLoginMiddleware:
    """Connecte automatiquement l'utilisateur unique s'il ne l'est pas déjà."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated:
            User = get_user_model()
            user = User.objects.filter(username=DEFAULT_USERNAME).first()
            if user is not None:
                login(request, user)
                # Rafraîchit request.user après login()
                request.user = user
        return self.get_response(request)
