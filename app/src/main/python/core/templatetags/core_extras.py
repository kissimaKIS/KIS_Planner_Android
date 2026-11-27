from django import template

from ..formats import formater_montant
from ..models import ParametresEntreprise

register = template.Library()


@register.filter
def montant(valeur, decimales=None):
    """{{ facture.montant_ttc|montant }} -> '15 000' (décimales de la devise de l'entreprise)."""
    if valeur in (None, ""):
        return ""
    if decimales is None:
        decimales = ParametresEntreprise.valeurs_courantes()["decimales"]
    return formater_montant(valeur, int(decimales))


@register.filter
def libelle_statut(valeur):
    from ..models import DevisFacture
    return dict(DevisFacture.STATUT_CHOICES).get(valeur, valeur)
