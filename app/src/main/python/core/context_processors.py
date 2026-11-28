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

def rappel_licence(request):
    """Rappel d'échéance (15 derniers jours) affiché dans la barre du haut de toutes les pages."""
    try:
        from .licence_utils import rappel_licence as message
        return {"rappel_licence": message()}
    except Exception:
        return {"rappel_licence": ""}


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