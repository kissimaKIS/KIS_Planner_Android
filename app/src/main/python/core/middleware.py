import hmac
import os

from django.contrib.auth import get_user_model, login
from django.http import HttpResponseForbidden, HttpResponseRedirect
from django.shortcuts import redirect
from django.urls import reverse
from .licence_utils import check_license

DEFAULT_USERNAME = "kis"
COOKIE_LOCAL = "kis_local"
CHEMIN_BOOTSTRAP = "/__bootstrap/"


class LocalTokenMiddleware:
    """N'accepte que les requêtes de la WebView de l'application.

    Le serveur Django écoute sur le loopback du téléphone, donc toute autre application
    installée pourrait l'appeler. Au démarrage, Kotlin génère un jeton aléatoire (variable
    d'environnement KIS_LOCAL_TOKEN) et ouvre /__bootstrap/?t=<jeton> dans la WebView : le
    cookie posé en retour est exigé ensuite sur chaque requête. Sans jeton configuré
    (développement sur PC, tests), le contrôle est désactivé.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        jeton = os.environ.get("KIS_LOCAL_TOKEN", "")
        if not jeton:
            return self.get_response(request)

        if request.path == CHEMIN_BOOTSTRAP:
            if not hmac.compare_digest(request.GET.get("t", ""), jeton):
                return HttpResponseForbidden("Accès refusé")
            suite = request.GET.get("next", "/")
            if not suite.startswith("/") or suite.startswith("//") or "\\" in suite:
                suite = "/"
            reponse = HttpResponseRedirect(suite)
            reponse.set_cookie(COOKIE_LOCAL, jeton, httponly=True, samesite="Strict")
            return reponse

        if hmac.compare_digest(request.COOKIES.get(COOKIE_LOCAL, ""), jeton):
            return self.get_response(request)
        return HttpResponseForbidden("Accès refusé")


class LicenceMiddleware:
    """Vérifie si l'application est activée."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Chemins autorisés sans licence (l'admin n'en fait plus partie)
        path = request.path
        allowed_paths = [
            reverse('activation'),
            reverse('htmx_verifier_activation'),
            reverse('renouveler_licence'),
            '/static/',
            '/media/',
        ]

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
                request.user = user
        return self.get_response(request)
