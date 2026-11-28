"""Le bouton WhatsApp de la facture télécharge le PDF avec le numéro du client (l'app Android l'envoie à WhatsApp)."""
import re
from decimal import Decimal as D
from urllib.parse import parse_qs, unquote, urlparse

import pytest
from django.urls import reverse

from core import services
from core.models import Client, DevisFacture, ProfilTechnicien


@pytest.fixture
def facture(db):
    c = Client.objects.create(nom="Traore", prenom="Moussa", telephone="76413630",
                              telephone_whatsapp="22376413630")
    t = ProfilTechnicien.objects.create(nom="Diarra")
    f = DevisFacture.objects.create(type_document="facture", client=c, technicien=t, statut="emise",
                                    taux_tva_applique=D("0"))
    services.remplacer_lignes(f, [{"designation": "Depannage", "quantite": D(1), "prix_unitaire": D(15000)}])
    return f


def lien_du_bouton(page):
    m = re.search(r'href="([^"]*telecharger[^"]*\?wa=[^"]*|[^"]*/pdf/\?wa=[^"]*)"', page)
    assert m, "lien WhatsApp + PDF introuvable"
    return m.group(1).replace("&amp;", "&")


def test_bouton_unique_pdf_whatsapp(gerant, facture):
    page = gerant.get(reverse("detail_facture", args=[facture.pk])).content.decode()
    url = urlparse(lien_du_bouton(page))
    assert url.path == reverse("telecharger_pdf", args=[facture.pk])
    q = parse_qs(url.query)
    assert q["wa"] == ["22376413630"]
    assert facture.numero in unquote(q["txt"][0]) and "joint" in q["txt"][0]
    assert "wa.me" not in page  # plus de second message texte


def test_le_pdf_se_telecharge_meme_avec_les_parametres_whatsapp(gerant, facture):
    r = gerant.get(reverse("telecharger_pdf", args=[facture.pk]) + "?wa=22376413630&txt=salut")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert "attachment" in r["Content-Disposition"]


def test_sans_numero_whatsapp_le_pdf_reste_partageable(gerant, facture):
    Client.objects.filter(pk=facture.client_id).update(telephone_whatsapp="", telephone="")
    page = gerant.get(reverse("detail_facture", args=[facture.pk])).content.decode()
    assert "Partager le PDF" in page and "?wa=" not in page


def test_bouton_repertoire_present_dans_les_formulaires(gerant, facture):
    for nom, args in (("creer_client", []), ("modifier_client", [facture.client_id]), ("creer_technicien", [])):
        page = gerant.get(reverse(nom, args=args)).content.decode()
        assert 'id="btn-contact"' in page and "choisirContact" in page, nom
