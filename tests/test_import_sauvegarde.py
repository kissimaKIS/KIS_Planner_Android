"""Import d'une sauvegarde : indépendant du nom/extension, jamais de réponse brute 400."""
import sqlite3

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from core import views


@pytest.fixture
def appliquees(monkeypatch, tmp_path, settings):
    settings.DATA_DIR = tmp_path
    vus = []
    monkeypatch.setattr(views, "_appliquer_base", lambda chemin, dossier: vus.append(chemin.name))
    return vus


def test_fichier_renomme_bin_accepte(gerant, appliquees):
    f = SimpleUploadedFile("kis_planner_x.bin", b"SQLite format 3\x00" + b"0" * 100)
    r = gerant.post(reverse("importer_sauvegarde"), {"fichier_db": f})
    assert r.status_code == 302 and r.url == reverse("dashboard")
    assert len(appliquees) == 1


def test_sans_fichier_redirige_avec_message(gerant, appliquees):
    r = gerant.post(reverse("importer_sauvegarde"), {})
    assert r.status_code == 302 and not appliquees


def test_import_local_nom_invalide_refuse(gerant, appliquees):
    r = gerant.post(reverse("importer_sauvegarde_locale"), {"nom": "../../etc/passwd"})
    assert r.status_code == 302 and not appliquees


def test_import_local_fichier_copie_par_l_app(gerant, appliquees, tmp_path):
    (tmp_path / "tmp").mkdir()
    nom = "import_android_20261128_182800.sqlite3"
    (tmp_path / "tmp" / nom).write_bytes(b"SQLite format 3\x00")
    r = gerant.post(reverse("importer_sauvegarde_locale"), {"nom": nom})
    assert r.status_code == 302 and r.url == reverse("dashboard")
    assert appliquees == [nom] and not (tmp_path / "tmp" / nom).exists()


def test_import_local_introuvable(gerant, appliquees):
    r = gerant.post(reverse("importer_sauvegarde_locale"), {"nom": "import_android_20261128_182800.sqlite3"})
    assert r.status_code == 302 and not appliquees


def test_contenu_invalide_message_clair(gerant, tmp_path, settings):
    settings.DATA_DIR = tmp_path
    f = SimpleUploadedFile("x.bin", b"pas une base")
    r = gerant.post(reverse("importer_sauvegarde"), {"fichier_db": f}, follow=True)
    assert r.status_code == 200
    assert "Import refusé" in r.content.decode()


def test_copies_de_securite_listees(gerant, tmp_path, settings, monkeypatch):
    from core import backup_utils as bu
    monkeypatch.setattr(bu, "_racine", lambda: tmp_path / "b")
    d = tmp_path / "b" / "securite_avant_restauration"
    d.mkdir(parents=True)
    (d / "kis_planner_1.sqlite3").write_bytes(b"x")
    page = gerant.get(reverse("sauvegardes")).content.decode()
    assert "Copies de sécurité" in page and "securite_avant_restauration/kis_planner_1.sqlite3" in page
