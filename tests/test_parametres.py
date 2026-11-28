"""Page Paramètres : plus de champ TVA (la TVA se règle par document) et enregistrement fiable."""
from decimal import Decimal

from django.urls import reverse

from core.models import ParametresEntreprise


def test_page_sans_champ_tva(gerant):
    page = gerant.get(reverse("parametres")).content.decode()
    assert 'name="taux_tva"' not in page


def test_enregistrement_sans_retaper_la_tva(gerant):
    p = ParametresEntreprise.get_instance()
    p.taux_tva = Decimal("18.00")
    p.save()
    r = gerant.post(reverse("parametres"), {"nom_entreprise": "KIS Test", "decimales": "0"})
    assert r.status_code == 302
    p = ParametresEntreprise.objects.get(pk=1)
    assert p.nom_entreprise == "KIS Test" and p.taux_tva == Decimal("18.00")


def test_valeurs_decimales_rendues_avec_un_point_dans_les_champs_number(gerant):
    """Régression : « 18,00 » (virgule française) dans un <input type=number> s'affichait vide."""
    page = gerant.get(reverse("parametres")).content.decode()
    import re
    for valeur in re.findall(r'type="number"[^>]*value="([^"]*)"', page):
        assert "," not in valeur
