"""Lot 3 : devis/factures — numérotation, totaux, paiements, conversion, statuts, droits, stats, PDF."""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from core import services
from core.formats import formater_montant
from core.models import (
    Client, CompteurDocument, DevisFacture, ParametresEntreprise, ProfilTechnicien,
)

D = Decimal


@pytest.fixture
def base(db):
    return (Client.objects.create(nom="Traore", prenom="Moussa", telephone="76413630"),
            ProfilTechnicien.objects.create(nom="Diarra", prenom="Ali"))


def creer(base, type_document="facture", lignes=None, statut="emise", **kw):
    c, t = base
    doc = DevisFacture.objects.create(type_document=type_document, client=c, technicien=t, statut=statut, **kw)
    services.remplacer_lignes(doc, lignes or [{"designation": "Depannage", "quantite": D(1), "prix_unitaire": D(10000)}])
    doc.refresh_from_db()
    return doc


# ── formats ──────────────────────────────────────────────────────────────────

def test_format_fcfa_sans_decimales():
    assert formater_montant(D("15000"), 0) == "15 000"
    assert formater_montant(D("1234567.5"), 0) == "1 234 568"  # arrondi commercial


def test_format_deux_decimales():
    assert formater_montant(D("1234.5"), 2) == "1 234,50"


# ── numérotation ─────────────────────────────────────────────────────────────

def test_numerotation_sequentielle_par_type(base):
    a, b = creer(base), creer(base)
    d = creer(base, "devis", statut="brouillon")
    an = date.today().year
    assert (a.numero, b.numero) == (f"FACT-{an}-0001", f"FACT-{an}-0002")
    assert d.numero == f"DEVIS-{an}-0001"


def test_pas_de_reutilisation_apres_suppression_du_dernier(base):
    a, b = creer(base), creer(base)
    b.lignes.all().delete()
    DevisFacture.objects.filter(pk=b.pk).delete()
    assert creer(base).numero.endswith("-0003")


def test_compteur_reprend_les_numeros_existants(base):
    c, t = base
    an = date.today().year
    DevisFacture.objects.bulk_create([DevisFacture(
        numero=f"FACT-{an}-0007", type_document="facture", client=c, technicien=t, date_emission=date.today())])
    CompteurDocument.objects.all().delete()
    assert creer(base).numero == f"FACT-{an}-0008"


# ── totaux ───────────────────────────────────────────────────────────────────

def test_totaux_lignes_remise_tva(base):
    doc = creer(base, lignes=[
        {"designation": "Main d'oeuvre", "quantite": D("2"), "prix_unitaire": D("5000")},
        {"designation": "Piece", "quantite": D("1"), "prix_unitaire": D("2500")}],
        remise_pourcent=D("10"), taux_tva_applique=D("18"))
    assert doc.total_lignes_ht == D("12500")
    assert doc.montant_remise == D("1250")
    assert doc.montant_ht == D("11250")
    assert doc.montant_tva == D("2025")
    assert doc.montant_ttc == D("13275")


def test_sans_tva(base):
    doc = creer(base, taux_tva_applique=D("0"))
    assert doc.montant_tva == 0 and doc.montant_ttc == D("10000")


def test_decimales_selon_reglage(base):
    p = ParametresEntreprise.get_instance()
    p.decimales = 2
    p.save()
    doc = creer(base, lignes=[{"designation": "x", "quantite": D("0.5"), "prix_unitaire": D("3.01")}],
                taux_tva_applique=D("0"))
    assert doc.montant_ttc == D("1.51")  # 1,505 arrondi commercial


# ── paiements ────────────────────────────────────────────────────────────────

def test_acompte_puis_solde(base):
    f = creer(base, taux_tva_applique=D("0"))
    services.enregistrer_paiement(f, D("4000"), moyen="mobile")
    f.refresh_from_db()
    assert f.statut == "partielle" and f.solde_restant == D("6000")
    services.enregistrer_paiement(f, D("6000"))
    f.refresh_from_db()
    assert f.statut == "payee" and f.solde_restant == 0 and f.date_paiement


def test_paiement_superieur_au_solde_refuse(base):
    f = creer(base, taux_tva_applique=D("0"))
    with pytest.raises(ValidationError):
        services.enregistrer_paiement(f, D("10001"))
    assert f.paiements.count() == 0


def test_paiement_sur_brouillon_ou_devis_refuse(base):
    with pytest.raises(ValidationError):
        services.enregistrer_paiement(creer(base, statut="brouillon"), D("1"))
    with pytest.raises(ValidationError):
        services.enregistrer_paiement(creer(base, "devis", statut="accepte"), D("1"))


def test_facture_payee_cree_livraison_si_active(base):
    f = creer(base, taux_tva_applique=D("0"))
    services.enregistrer_paiement(f, D("10000"))
    assert f.livraison


def test_livraison_desactivable(base):
    p = ParametresEntreprise.get_instance()
    p.livraisons_actives = False
    p.save()
    f = creer(base, taux_tva_applique=D("0"))
    services.enregistrer_paiement(f, D("10000"))
    assert not hasattr(DevisFacture.objects.get(pk=f.pk), "livraison")


# ── conversion / duplication ─────────────────────────────────────────────────

def test_conversion_devis_accepte(base):
    devis = creer(base, "devis", statut="accepte", remise_pourcent=D("5"))
    facture, creee = services.convertir_devis_en_facture(devis)
    assert creee and facture.type_document == "facture" and facture.statut == "brouillon"
    assert facture.document_origine == devis
    assert facture.montant_ht == devis.montant_ht and facture.lignes.count() == 1


def test_conversion_une_seule_fois(base):
    devis = creer(base, "devis", statut="accepte")
    f1, _ = services.convertir_devis_en_facture(devis)
    f2, creee = services.convertir_devis_en_facture(devis)
    assert f1.pk == f2.pk and not creee


def test_conversion_refusee_si_devis_non_accepte(base):
    with pytest.raises(ValidationError):
        services.convertir_devis_en_facture(creer(base, "devis", statut="envoye"))


def test_duplication_donne_un_brouillon_neuf(base):
    f = creer(base)
    copie = services.dupliquer_document(f)
    assert copie.pk != f.pk and copie.numero != f.numero and copie.statut == "brouillon"
    assert copie.montant_ht == f.montant_ht and copie.lignes.count() == f.lignes.count()


# ── statuts automatiques ─────────────────────────────────────────────────────

def test_facture_en_retard_et_devis_expire(base):
    hier = date.today() - timedelta(days=1)
    f = creer(base, date_echeance=hier)
    d = creer(base, "devis", statut="envoye", date_validite=hier)
    ok = creer(base, date_echeance=date.today() + timedelta(days=3))
    services.maj_statuts_automatiques()
    for x in (f, d, ok):
        x.refresh_from_db()
    assert (f.statut, d.statut, ok.statut) == ("en_retard", "expire", "emise")


def test_validite_devis_par_defaut(base):
    d = creer(base, "devis", statut="brouillon")
    assert d.date_validite == d.date_emission + timedelta(days=30)


# ── vues ─────────────────────────────────────────────────────────────────────

def donnees(base, **extra):
    c, t = base
    d = {"type_document": "facture", "statut": "emise", "client": c.pk, "technicien": t.pk,
         "taux_tva_applique": "18", "remise_pourcent": "0", "date_emission": date.today().isoformat(),
         "ligne_designation": ["Depannage", "Cable"], "ligne_quantite": ["1", "2"], "ligne_prix": ["10 000", "1500,50"]}
    d.update(extra)
    return d


def test_creation_via_formulaire(gerant, base):
    r = gerant.post(reverse("creer_facture"), donnees(base))
    assert r.status_code == 302
    doc = DevisFacture.objects.get()
    assert doc.lignes.count() == 2 and doc.montant_ht == D("13001.00")


def test_creation_sans_ligne_refusee(gerant, base):
    r = gerant.post(reverse("creer_facture"), donnees(base, ligne_designation=[""], ligne_quantite=[""], ligne_prix=[""]))
    assert r.status_code == 200 and DevisFacture.objects.count() == 0


def test_creation_prix_negatif_ou_tva_absurde_refuses(gerant, base):
    assert gerant.post(reverse("creer_facture"), donnees(base, ligne_prix=["-5", "1"])).status_code == 200
    assert gerant.post(reverse("creer_facture"), donnees(base, taux_tva_applique="500")).status_code == 200
    assert DevisFacture.objects.count() == 0


def test_creation_payee_enregistre_un_paiement(gerant, base):
    gerant.post(reverse("creer_facture"), donnees(base, statut="payee", moyen_paiement="especes"))
    doc = DevisFacture.objects.get()
    assert doc.statut == "payee" and doc.paiements.count() == 1 and doc.total_paye == doc.montant_ttc


def test_document_emis_non_modifiable_mais_brouillon_oui(gerant, base):
    emis = creer(base)
    assert gerant.get(reverse("modifier_facture", args=[emis.pk])).status_code == 302
    brouillon = creer(base, statut="brouillon")
    assert gerant.get(reverse("modifier_facture", args=[brouillon.pk])).status_code == 200
    r = gerant.post(reverse("modifier_facture", args=[brouillon.pk]), donnees(base, statut="emise"))
    assert r.status_code == 302
    brouillon.refresh_from_db()
    assert brouillon.statut == "emise" and brouillon.lignes.count() == 2


def test_transitions_interdites(gerant, base):
    f = creer(base, statut="payee")
    gerant.post(reverse("htmx_statut_facture", args=[f.pk]), {"statut": "brouillon"})
    f.refresh_from_db()
    assert f.statut == "payee"


def test_annulation_refusee_si_paiement(gerant, base):
    f = creer(base, taux_tva_applique=D("0"))
    services.enregistrer_paiement(f, D("1000"))
    gerant.post(reverse("htmx_statut_facture", args=[f.pk]), {"statut": "annulee"})
    f.refresh_from_db()
    assert f.statut == "partielle"


def test_marquer_payee_cree_le_paiement_du_solde(gerant, base):
    f = creer(base, taux_tva_applique=D("0"))
    gerant.post(reverse("htmx_statut_facture", args=[f.pk]), {"statut": "payee"})
    f.refresh_from_db()
    assert f.statut == "payee" and f.total_paye == D("10000")


def test_paiement_via_vue_et_montant_invalide(gerant, base):
    f = creer(base, taux_tva_applique=D("0"))
    gerant.post(reverse("paiement_facture", args=[f.pk]), {"montant": "abc"})
    assert f.paiements.count() == 0
    gerant.post(reverse("paiement_facture", args=[f.pk]), {"montant": "2 500", "moyen": "mobile"})
    f.refresh_from_db()
    assert f.statut == "partielle" and f.total_paye == D("2500")


def test_paiement_et_statut_exigent_post(gerant, base):
    f = creer(base)
    assert gerant.get(reverse("paiement_facture", args=[f.pk])).status_code == 405
    assert gerant.get(reverse("convertir_devis_facture", args=[f.pk])).status_code == 405


def test_detail_liste_et_pdf(gerant, base):
    f = creer(base, remise_pourcent=D("10"))
    services.enregistrer_paiement(f, D("1000"))
    assert gerant.get(reverse("detail_facture", args=[f.pk])).status_code == 200
    assert gerant.get(reverse("liste_factures") + "?statut=a_encaisser&q=Traore").status_code == 200
    r = gerant.get(reverse("telecharger_pdf", args=[f.pk]))
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    d = creer(base, "devis", statut="envoye")
    assert gerant.get(reverse("telecharger_pdf", args=[d.pk])).content.startswith(b"%PDF")


def test_formulaire_creation_s_affiche(gerant, base):
    assert gerant.get(reverse("creer_facture")).status_code == 200


def test_technicien_ne_voit_pas_les_documents_des_autres(client, django_user_model, monkeypatch, base):
    import core.middleware as mw
    monkeypatch.setattr(mw, "check_license", lambda: True)
    f = creer(base)
    u = django_user_model.objects.create_user("tech", password="pw-test-123")
    ProfilTechnicien.objects.create(nom="Autre", user=u) if hasattr(ProfilTechnicien, "user") else None
    client.force_login(u)
    assert client.get(reverse("detail_facture", args=[f.pk])).status_code in (302, 404)


# ── statistiques : revenu au mois du paiement ────────────────────────────────

def test_stats_par_date_de_paiement(gerant, base):
    f = creer(base, taux_tva_applique=D("0"), date_emission=date(date.today().year, 1, 10))
    services.enregistrer_paiement(f, D("10000"), date(date.today().year, 3, 5))
    r = gerant.get(reverse("statistiques"))
    mois = {s["mois"] if "mois" in s else s.get("nom"): s["revenu"] for s in r.context["stats_mois"]}
    revenus = [s["revenu"] for s in r.context["stats_mois"]]
    assert revenus[2] == D("10000") and revenus[0] == 0


def test_message_whatsapp_honnete_sur_la_piece_jointe(base):
    f = creer(base)
    p = ParametresEntreprise.get_instance()
    assert "joint" not in services.message_document(f, p).replace("par ailleurs", "")
    assert "joint" in services.message_document(f, p, pdf_joint=True)
