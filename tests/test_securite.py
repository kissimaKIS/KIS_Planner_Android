"""Lot 1 : jeton local, routes de sauvegarde, méthodes HTTP."""
import pytest


@pytest.fixture
def jeton(monkeypatch):
    monkeypatch.setenv("KIS_LOCAL_TOKEN", "jeton-secret-123")
    return "jeton-secret-123"


def test_sans_cookie_acces_refuse(client, jeton):
    assert client.get("/dashboard/").status_code == 403


def test_mauvais_cookie_refuse(client, jeton):
    client.cookies["kis_local"] = "autre"
    assert client.get("/dashboard/").status_code == 403


def test_bootstrap_pose_le_cookie_et_redirige(client, jeton):
    r = client.get("/__bootstrap/", {"t": jeton, "next": "/rdv/3/"})
    assert r.status_code == 302 and r["Location"] == "/rdv/3/"
    assert r.cookies["kis_local"].value == jeton
    assert r.cookies["kis_local"]["httponly"]


def test_bootstrap_mauvais_jeton(client, jeton):
    assert client.get("/__bootstrap/", {"t": "faux"}).status_code == 403


@pytest.mark.parametrize("cible", ["//evil.com", "https://evil.com", "javascript:alert(1)"])
def test_bootstrap_refuse_redirection_externe(client, jeton, cible):
    r = client.get("/__bootstrap/", {"t": jeton, "next": cible})
    assert r.status_code == 302 and r["Location"] == "/"


def test_avec_cookie_valide_la_requete_passe(client, jeton):
    client.cookies["kis_local"] = jeton
    # pas de licence : on arrive jusqu'au middleware de licence (302 vers activation), pas 403
    r = client.get("/dashboard/")
    assert r.status_code == 302 and "activation" in r["Location"]


def test_sans_jeton_configure_pas_de_blocage(client):
    r = client.get("/dashboard/")
    assert r.status_code != 403


def test_admin_non_exempte_de_licence(client):
    r = client.get("/admin/")
    assert r.status_code == 302 and "activation" in r["Location"]


@pytest.mark.django_db
def test_annuler_rdv_refuse_le_get(gerant):
    assert gerant.get("/rdv/1/annuler/").status_code == 405


@pytest.mark.django_db
@pytest.mark.parametrize("chemin", ["../../licence.dat", "/etc/passwd", "..\\..\\licence.dat", "manuel/../../licence.dat"])
def test_telechargement_refuse_chemins_hors_sauvegardes(gerant, chemin):
    r = gerant.get("/parametres/sauvegardes/telecharger/", {"chemin": chemin})
    assert r.status_code == 302  # message d'erreur + retour, aucun fichier servi


@pytest.mark.django_db
def test_suppression_refuse_chemin_hors_sauvegardes(gerant, tmp_path):
    cible = tmp_path / "important.sqlite3"
    cible.write_bytes(b"x")
    gerant.post("/parametres/sauvegardes/supprimer/", {"chemin": str(cible)})
    assert cible.exists()


@pytest.mark.django_db
def test_restauration_exige_post_et_gerant(client, django_user_model, monkeypatch):
    import core.middleware as mw
    monkeypatch.setattr(mw, "check_license", lambda: True)
    u = django_user_model.objects.create_user("simple", password="x")
    client.force_login(u)
    r = client.post("/parametres/sauvegardes/restaurer/", {"chemin": "manuel/x.sqlite3"})
    assert r.status_code == 302 and r["Location"].endswith("/dashboard/")
