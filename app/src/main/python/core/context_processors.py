"""
TechPlanner - Context processors
Injecte les paramètres entreprise dans tous les templates.
"""

from .models import ParametresEntreprise


def parametres_entreprise(request):
    """Rend les paramètres entreprise disponibles dans tous les templates."""
    try:
        params = ParametresEntreprise.get_instance()
    except Exception:
        params = None
    from django.conf import settings
    return {'params_entreprise': params,
            'app_version': settings.APP_VERSION, 'app_build': settings.APP_BUILD}

def utilisateur_infos(request):
    est_gerant = False

    if request.user.is_authenticated:
        est_gerant = (
            request.user.is_superuser
            or request.user.groups.filter(
                name="Gérants"
            ).exists()
        )

    return {
        "est_gerant": est_gerant,
    }