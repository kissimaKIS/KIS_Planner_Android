"""Message de rappel de RDV envoyé au client par WhatsApp (modèle personnalisable)."""
from datetime import timedelta
from urllib.parse import parse_qs, unquote, urlparse

import pytest
from django.urls import reverse
from django.utils import timezone

from core import services
from core.models import Client, ParametresEntreprise, ProfilTechnicien, RendezVous


@pytest.fixture
def rdv(db):
    c = Client.objects.create(nom="Traore", prenom="Moussa", telephone="76413630")
    t = ProfilTechnicien.objects.create(nom="Diarra", prenom="Ali")
    d = (timezone.localtime() + timedelta(days=1)).replace(hour=9, minute=30, second=0, microsecond=0)
    return RendezVous.objects.create(client=c, technicien=t, titre="Depannage", date_debut=d,
                                     adresse_intervention="Hamdallaye")


def test_message_par_defaut(rdv):
    m = services.message_rappel_rdv(rdv, ParametresEntreprise.get_instance())
    assert "Moussa" in m and "09:30" in m and "Depannage" in m and "Hamdallaye" in m
    assert "{" not in m


def test_modele_personnalise_et_variable_inconnue(rdv):
    p = ParametresEntreprise.get_instance()
    p.modele_rappel_client = "Salut {client}, RDV a {heure} avec {entreprise} {inconnue}"
    m = services.message_rappel_rdv(rdv, p)
    assert m.startswith("Salut Moussa, RDV a 09:30 avec ") and "{inconnue}" in m


def test_bouton_sur_la_fiche_rdv(gerant, rdv):
    page = gerant.get(reverse("detail_rdv", args=[rdv.pk])).content.decode()
    assert "Rappeler le RDV sur WhatsApp" in page
    assert "wa.me/22376413630" in page


def test_pas_de_bouton_si_rdv_termine(gerant, rdv):
    rdv.statut = "termine"
    rdv.save()
    assert "Rappeler le RDV sur WhatsApp" not in gerant.get(reverse("detail_rdv", args=[rdv.pk])).content.decode()


def test_modele_enregistre_depuis_les_parametres(gerant, db):
    gerant.post(reverse("parametres"), {"nom_entreprise": "KIS", "devise": "XOF", "symbole_devise": "F",
                                        "decimales": 0, "validite_devis_jours": 30,
                                        "modele_rappel_client": "Bonjour {client} !"})
    assert ParametresEntreprise.objects.get(pk=1).modele_rappel_client == "Bonjour {client} !"
