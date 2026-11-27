"""Formatage des montants : séparateur de milliers et nombre de décimales de la devise.

Le FCFA n'a pas de centimes : « 15 000 FCFA » et non « 15000.00 ». Le nombre de décimales est
un réglage de l'entreprise (ParametresEntreprise.decimales, 0 par défaut).
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

ESPACE_INSECABLE = " "


def arrondir(valeur, decimales):
    """Arrondi commercial (0,5 -> au-dessus) à `decimales` décimales."""
    return Decimal(valeur).quantize(Decimal(1).scaleb(-int(decimales)), rounding=ROUND_HALF_UP)


def formater_montant(valeur, decimales=0):
    """15000 -> '15 000' ; 1234.5 avec 2 décimales -> '1 234,50'."""
    try:
        d = arrondir(valeur, decimales)
    except (InvalidOperation, TypeError, ValueError):
        return str(valeur)
    signe = "-" if d < 0 else ""
    entier, _, fraction = f"{abs(d):f}".partition(".")
    groupes = f"{int(entier):,}".replace(",", ESPACE_INSECABLE)
    return f"{signe}{groupes}" + (f",{fraction}" if int(decimales) > 0 else "")
