"""Lot 4 : conflits d'agenda, doublon client, fiche client, indicateurs du tableau de bord."""
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.urls import reverse
from django.utils import timezone

from core import agenda, services
from core.models import Client, DevisFacture, ProfilTechnicien, RendezVous


@pytest.fixture
def base(db):
    return (Client.objects.create(nom="Traore", prenom="Moussa", telephone="76413630"),
            ProfilTechnicien.objects.create(nom="Diarra", prenom="Ali"))


def rdv(base, debut, fin=None, **kw):
    c, t = base
    return RendezVous.objects.create(client=c, technicien=t, titre=kw.pop("titre", "Depannage"),
                                     date_debut=debut, date_fin=fin, **kw)


def demain_a(h, m=0):
    return (timezone.localtime() + timedelta(days=1)).replace(hour=h, minute=m, second=0, microsecond=0)


def champ(dt):
    return dt.strftime("%Y-%m-%dT%H:%M")


def donnees(base, debut, fin="", **extra):
    c, t = base
    d = {"technicien": t.pk, "client": c.pk, "titre": "Install", "date_debut": champ(debut),
         "date_fin": fin, "priorite": "normale"}
    d.update(extra)
    return d


def test_conflit_detecte_et_chevauchement_seulement(base):
    t = base[1]
    rdv(base, demain_a(9), demain_a(10))
    assert agenda.conflits(t, demain_a(9, 30))
    assert not agenda.conflits(t, demain_a(10))          # bout à bout : pas de conflit
    assert not agenda.conflits(t, demain_a(8), demain_a(9))


def test_rdv_sans_fin_dure_une_heure(base):
    rdv(base, demain_a(9))
    assert agenda.conflits(base[1], demain_a(9, 30))
    assert not agenda.conflits(base[1], demain_a(10))


def test_rdv_annule_ne_bloque_pas(base):
    rdv(base, demain_a(9), demain_a(10), statut="annule")
    assert not agenda.conflits(base[1], demain_a(9, 15))


def test_modification_s_exclut_elle_meme(base):
    r = rdv(base, demain_a(9), demain_a(10))
    assert not agenda.conflits(base[1], demain_a(9), demain_a(10), exclure_pk=r.pk)


def test_creation_rdv_refusee_en_cas_de_conflit_puis_forcee(gerant, base):
    rdv(base, demain_a(9), demain_a(10))
    r = gerant.post(reverse("creer_rdv"), donnees(base, demain_a(9, 30)))
    assert r.status_code == 200 and RendezVous.objects.count() == 1
    assert "déjà un rendez-vous" in r.content.decode()
    r = gerant.post(reverse("creer_rdv"), donnees(base, demain_a(9, 30), forcer="1"))
    assert r.status_code == 302 and RendezVous.objects.count() == 2


def test_creation_rdv_sans_conflit(gerant, base):
    r = gerant.post(reverse("creer_rdv"), donnees(base, demain_a(14)))
    assert r.status_code == 302 and RendezVous.objects.count() == 1


def test_doublon_client_signale_puis_force(gerant, base):
    d = {"nom": "Autre", "telephone": "76413630"}
    r = gerant.post(reverse("creer_client"), d)
    assert r.status_code == 200 and Client.objects.count() == 1
    assert "a déjà ce numéro" in r.content.decode()
    assert gerant.post(reverse("creer_client"), {**d, "forcer": "1"}).status_code == 302
    assert Client.objects.count() == 2


def test_fiche_client_avec_solde_du(gerant, base):
    c, t = base
    f = DevisFacture.objects.create(type_document="facture", client=c, technicien=t, statut="emise",
                                    taux_tva_applique=D("0"))
    services.remplacer_lignes(f, [{"designation": "x", "quantite": D(1), "prix_unitaire": D(10000)}])
    services.enregistrer_paiement(f, D(4000))
    r = gerant.get(reverse("detail_client", args=[c.pk]))
    assert r.status_code == 200 and r.context["solde_du"] == D("6000")
    assert f.numero in r.content.decode()


def test_dashboard_indicateurs(gerant, base):
    c, t = base
    f = DevisFacture.objects.create(type_document="facture", client=c, technicien=t, statut="emise",
                                    taux_tva_applique=D("0"))
    services.remplacer_lignes(f, [{"designation": "x", "quantite": D(1), "prix_unitaire": D(2500)}])
    DevisFacture.objects.create(type_document="devis", client=c, technicien=t, statut="envoye")
    r = gerant.get(reverse("dashboard"))
    assert r.status_code == 200
    assert r.context["a_encaisser_total"] == D("2500") and r.context["devis_en_attente"] == 1


def test_modification_rdv_refusee_en_cas_de_conflit_puis_forcee(gerant, base):
    rdv(base, demain_a(9), demain_a(10))
    r2 = rdv(base, demain_a(14), demain_a(15))
    r = gerant.post(reverse("modifier_rdv", args=[r2.pk]), donnees(base, demain_a(9, 30)))
    assert r.status_code == 200 and "déjà un rendez-vous" in r.content.decode()
    r2.refresh_from_db()
    assert timezone.localtime(r2.date_debut).hour == 14          # rien n'a été enregistré
    r = gerant.post(reverse("modifier_rdv", args=[r2.pk]), donnees(base, demain_a(9, 30), forcer="1"))
    assert r.status_code == 302
    r2.refresh_from_db()
    assert timezone.localtime(r2.date_debut).hour == 9


def test_modification_adresse_sans_changer_le_creneau_ne_bloque_pas(gerant, base):
    rdv(base, demain_a(9), demain_a(10))
    r2 = rdv(base, demain_a(9, 30), demain_a(10, 30))             # déjà en chevauchement (forcé avant)
    d = donnees(base, demain_a(9, 30), champ(demain_a(10, 30)), adresse_intervention="Bamako")
    r = gerant.post(reverse("modifier_rdv", args=[r2.pk]), d)
    assert r.status_code == 302
    r2.refresh_from_db()
    assert r2.adresse_intervention == "Bamako"


def test_modification_rdv_sans_conflit(gerant, base):
    r1 = rdv(base, demain_a(9), demain_a(10))
    r = gerant.post(reverse("modifier_rdv", args=[r1.pk]), donnees(base, demain_a(16)))
    assert r.status_code == 302
