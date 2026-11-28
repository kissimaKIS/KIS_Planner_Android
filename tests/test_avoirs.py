"""Avoirs (notes de crédit) : création, plafond, effet sur le reste à payer, statut, stats, PDF."""
from decimal import Decimal as D

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from core import services
from core.models import Client, DevisFacture, ProfilTechnicien
from tests.test_documents import creer  # noqa: F401  (réutilise l'aide de création)


@pytest.fixture
def base(db):
    return (Client.objects.create(nom="Traore", prenom="Moussa", telephone="76413630"),
            ProfilTechnicien.objects.create(nom="Diarra", prenom="Ali"))


def facture(base, prix=10000, statut="emise"):
    return creer(base, lignes=[{"designation": "Depannage", "quantite": D(1), "prix_unitaire": D(prix)}],
                 statut=statut, taux_tva_applique=D("0"))


def test_avoir_copie_les_lignes_numero_av_et_origine(base):
    f = facture(base)
    a = services.creer_avoir(f)
    assert a.type_document == "avoir" and a.statut == "brouillon"
    assert a.numero.startswith(f"AV-{timezone.localdate().year}-")
    assert a.document_origine == f and a.montant_ttc == f.montant_ttc


def test_pas_d_avoir_sur_brouillon_ni_devis(base):
    with pytest.raises(ValidationError):
        services.creer_avoir(facture(base, statut="brouillon"))
    with pytest.raises(ValidationError):
        services.creer_avoir(creer(base, "devis", statut="envoye"))


def test_avoir_total_sur_facture_impayee_annule_la_facture(base):
    f = facture(base)
    a = services.emettre_avoir(services.creer_avoir(f))
    f.refresh_from_db()
    assert a.statut == "emise" and f.statut == "annulee" and f.solde_restant == 0


def test_avoir_partiel_reduit_le_reste_a_payer(base):
    f = facture(base, prix=10000)
    a = services.creer_avoir(f)
    services.remplacer_lignes(a, [{"designation": "Remise geste", "quantite": D(1), "prix_unitaire": D(3000)}])
    a.refresh_from_db()
    services.emettre_avoir(a)
    f.refresh_from_db()
    assert f.statut == "emise" and f.solde_restant == D("7000")
    services.enregistrer_paiement(f, D("7000"))
    f.refresh_from_db()
    assert f.statut == "payee"


def test_avoir_ne_peut_pas_depasser_la_facture(base):
    f = facture(base, prix=10000)
    a1 = services.creer_avoir(f)
    a2 = services.creer_avoir(f)
    services.emettre_avoir(a1)           # crédite 100 %
    f.refresh_from_db()
    with pytest.raises(ValidationError):
        services.emettre_avoir(a2)       # plus rien à créditer


def test_avoir_vide_refuse(base):
    a = services.creer_avoir(facture(base))
    services.remplacer_lignes(a, [])
    a.refresh_from_db()
    with pytest.raises(ValidationError):
        services.emettre_avoir(a)


def test_avoir_sur_facture_payee_ne_change_pas_le_statut_payee(base):
    f = facture(base)
    services.enregistrer_paiement(f, D("10000"))
    f.refresh_from_db()
    a = services.emettre_avoir(services.creer_avoir(f))
    f.refresh_from_db()
    assert f.statut == "payee" and a.statut == "emise"


def test_un_avoir_ne_se_modifie_plus_apres_emission_et_n_encaisse_pas(base):
    a = services.emettre_avoir(services.creer_avoir(facture(base)))
    assert not a.est_modifiable and not a.peut_encaisser


def test_parcours_http_creation_emission_pdf_liste(gerant, base):
    f = facture(base)
    r = gerant.post(reverse("creer_avoir", args=[f.pk]))
    a = DevisFacture.objects.get(type_document="avoir")
    assert r.status_code == 302 and r.url == reverse("modifier_facture", args=[a.pk])
    assert gerant.get(reverse("modifier_facture", args=[a.pk])).status_code == 200
    r = gerant.post(reverse("htmx_statut_facture", args=[a.pk]), {"statut": "emise"})
    a.refresh_from_db()
    assert r.status_code == 200 and a.statut == "emise"
    page = gerant.get(reverse("detail_facture", args=[a.pk])).content.decode()
    assert f.numero in page and "Avoir émis" in page
    assert "Avoir " + a.numero in gerant.get(reverse("detail_facture", args=[f.pk])).content.decode()
    assert gerant.get(reverse("telecharger_pdf", args=[a.pk])).content.startswith(b"%PDF")
    assert gerant.get(reverse("telecharger_pdf", args=[f.pk])).content.startswith(b"%PDF")
    assert gerant.get(reverse("liste_factures") + "?type=avoir").status_code == 200


def test_revenu_des_statistiques_net_des_avoirs(gerant, base):
    f = facture(base, prix=10000)
    services.enregistrer_paiement(f, D("10000"))
    f.refresh_from_db()
    a = services.creer_avoir(f)
    services.remplacer_lignes(a, [{"designation": "Geste", "quantite": D(1), "prix_unitaire": D(2000)}])
    a.refresh_from_db()
    services.emettre_avoir(a)
    r = gerant.get(reverse("statistiques"))
    assert r.status_code == 200 and r.context["total_annuel"] == D("8000")
