"""Lot 2 : RDV reportés, signal de resynchronisation, contrat de schéma lu par le code Kotlin."""
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.db import connection
from django.utils import timezone

from core import android_bridge
from core.models import Client, ParametresEntreprise, ProfilTechnicien, RendezVous


@pytest.fixture
def base(db):
    c = Client.objects.create(nom="Traore", prenom="Moussa", telephone="76413630")
    t = ProfilTechnicien.objects.create(nom="Diarra", prenom="Ali")
    return c, t


def faire_rdv(base, debut=None, **kw):
    c, t = base
    return RendezVous.objects.create(
        client=c, technicien=t, titre=kw.pop("titre", "Depannage"),
        date_debut=debut or timezone.now() + timedelta(hours=2), **kw)


# ── un RDV reporté reste un RDV actif ────────────────────────────────────────

def test_reporte_est_un_statut_actif():
    assert set(RendezVous.STATUTS_ACTIFS) == {"planifie", "en_cours", "reporte"}


def test_rdv_reporte_peut_etre_cloture(gerant, base):
    rdv = faire_rdv(base, statut="reporte")
    r = gerant.post(f"/rdv/{rdv.pk}/cloturer/", {"notes_technicien": "ok"})
    assert r.status_code == 200
    rdv.refresh_from_db()
    assert rdv.statut == "termine" and rdv.notes_technicien == "ok"


def test_dashboard_compte_les_rdv_reportes_en_attente(gerant, base):
    faire_rdv(base, statut="reporte", debut=timezone.now().replace(hour=12, minute=0))
    faire_rdv(base, statut="planifie", debut=timezone.now().replace(hour=13, minute=0))
    faire_rdv(base, statut="annule", debut=timezone.now().replace(hour=14, minute=0))
    r = gerant.get("/dashboard/")
    assert r.status_code == 200
    assert r.context["rdv_en_attente"] == 2


def test_modifier_la_date_garde_le_rdv_actif(gerant, base):
    rdv = faire_rdv(base)
    nouvelle = (timezone.localtime(rdv.date_debut) + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
    r = gerant.post(f"/rdv/{rdv.pk}/modifier/", {
        "technicien": base[1].pk, "client": base[0].pk, "titre": rdv.titre, "date_debut": nouvelle,
    })
    assert r.status_code == 302
    rdv.refresh_from_db()
    assert rdv.statut == "reporte" and rdv.statut in RendezVous.STATUTS_ACTIFS


def test_filtre_actifs_dans_la_liste(gerant, base):
    faire_rdv(base, statut="reporte")
    faire_rdv(base, statut="termine")
    r = gerant.get("/rdv/", {"statut": "actifs"})
    assert len(r.context["rdv_liste"]) == 1


# ── resynchronisation des alarmes Android ───────────────────────────────────

def test_bridge_sans_android_ne_fait_rien():
    assert android_bridge.resynchroniser_rappels() is False


@pytest.fixture
def compteur(monkeypatch):
    appels = []
    monkeypatch.setattr(android_bridge, "resynchroniser_rappels", lambda: appels.append(1))
    return appels


def test_creation_modification_suppression_declenchent_la_resync(base, compteur, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        rdv = faire_rdv(base)
    assert len(compteur) == 1
    with django_capture_on_commit_callbacks(execute=True):
        rdv.titre = "Autre"
        rdv.save()
    assert len(compteur) == 2
    with django_capture_on_commit_callbacks(execute=True):
        rdv.delete()
    assert len(compteur) == 3


def test_changement_des_reglages_declenche_la_resync(db, compteur, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        p = ParametresEntreprise.get_instance()
        p.rappel_avant_1 = 30
        p.save()
    assert len(compteur) >= 1


# ── réglages de rappel ──────────────────────────────────────────────────────

def test_reglages_par_defaut(db):
    p = ParametresEntreprise.get_instance()
    assert (p.rappel_veille, p.rappel_avant_1, p.rappel_avant_2, p.rappel_recap_heure) == (True, 60, 15, "07:30")


def post_params(gerant, **extra):
    data = {"nom_entreprise": "KIS", "taux_tva": "18", "devise": "XOF", "symbole_devise": "FCFA"}
    data.update(extra)
    return gerant.post("/parametres/", data)


def test_enregistrement_des_reglages(gerant, db):
    post_params(gerant, rappel_veille="on", rappel_avant_1="45", rappel_avant_2="0", rappel_recap_heure="08:15")
    p = ParametresEntreprise.get_instance()
    assert (p.rappel_veille, p.rappel_avant_1, p.rappel_avant_2, p.rappel_recap_heure) == (True, 45, 0, "08:15")


def test_decocher_la_veille_et_vider_le_recap(gerant, db):
    post_params(gerant, rappel_avant_1="60", rappel_avant_2="15", rappel_recap_heure="")
    p = ParametresEntreprise.get_instance()
    assert p.rappel_veille is False and p.rappel_recap_heure == ""


@pytest.mark.parametrize("brut,attendu", [("abc", 60), ("-5", 60), ("99999", 60), ("90", 90)])
def test_delai_invalide_ignore(gerant, db, brut, attendu):
    post_params(gerant, rappel_avant_1=brut, rappel_avant_2="15")
    assert ParametresEntreprise.get_instance().rappel_avant_1 == attendu


@pytest.mark.parametrize("brut", ["25:00", "7h30", "12:60", "x"])
def test_heure_de_recap_invalide_desactive_le_recap(gerant, db, brut):
    post_params(gerant, rappel_recap_heure=brut)
    assert ParametresEntreprise.get_instance().rappel_recap_heure == ""


# ── contrat avec le code Kotlin (lecture directe de SQLite) ─────────────────

def colonnes(table):
    with connection.cursor() as cur:
        cur.execute(f"PRAGMA table_info({table})")
        return {ligne[1] for ligne in cur.fetchall()}


def test_schema_lu_par_kotlin(db):
    assert {"id", "titre", "date_debut", "statut", "client_id"} <= colonnes("core_rendezvous")
    assert {"id", "nom", "prenom", "telephone"} <= colonnes("core_client")
    assert {"statut", "date_echeance"} <= colonnes("core_devisfacture")
    assert {"rappel_veille", "rappel_avant_1", "rappel_avant_2", "rappel_recap_heure"} <= colonnes("core_parametresentreprise")


def test_format_des_dates_stockees_est_celui_attendu_par_kotlin(base):
    paris = ZoneInfo("Europe/Paris")
    debut = datetime(2026, 6, 1, 14, 0, tzinfo=paris)  # 12:00 UTC (été)
    rdv = faire_rdv(base, debut=debut)
    with connection.cursor() as cur:
        cur.execute("SELECT CAST(date_debut AS TEXT) FROM core_rendezvous WHERE id=%s", [rdv.pk])
        brut = cur.fetchone()[0]
    # Kotlin lit "yyyy-MM-dd HH:mm:ss" (espace, pas de T) exprimé en UTC
    assert re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(\.\d+)?$", brut)
    assert brut.startswith("2026-06-01 12:00:00")
