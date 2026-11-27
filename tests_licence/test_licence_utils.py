"""Tests de la licence de KIS Planner Android (hors de app/src/main/python : ils ne partent pas dans l'APK).

Lancer depuis KIS_Planner_Android :  python -m pytest -q tests_licence
"""
import hashlib
import importlib
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent / "app" / "src" / "main" / "python"
sys.path[:0] = [str(RACINE), str(RACINE / "core")]


def cle(machine, jours, fin):
    exp = fin.strftime("%Y%m%d")
    sig = hashlib.sha256((machine + "KIS_SECRET_2026" + str(jours) + exp).encode()).hexdigest()[:8].upper()
    return f"KIS-{sig[:4]}-{sig[4:]}-{jours}-{exp}"


@pytest.fixture
def lic(monkeypatch, tmp_path):
    monkeypatch.setenv("KIS_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("KIS_ANDROID_ID", "abc")
    import licence_utils
    return importlib.reload(licence_utils)


def test_cle_v1_historique_refusee_meme_valide(lic):
    """Une clé v1 est correctement signée (SHA-256 + secret) mais n'est plus acceptée :
    ce secret est lisible dans l'APK, donc n'importe qui pourrait en fabriquer."""
    k = cle(lic.get_machine_id(), 30, datetime.now() + timedelta(days=30))
    assert lic.save_license(k) is False and lic.check_license() is False


def test_cle_v1_deja_enregistree_est_invalidee(lic):
    """Licence v1 déjà stockée par une ancienne version : refusée après mise à jour."""
    exp = datetime.now() + timedelta(days=30)
    lic.get_license_file().write_text(json.dumps({
        "key": cle(lic.get_machine_id(), 30, exp), "expiry": exp.strftime("%Y-%m-%d")}))
    assert lic.check_license() is False


def test_texte_quelconque_refuse(lic):
    assert lic.save_license("n'importe quoi") is False


CLE_V4 = ("KIS-V4-SUB-0-S1-360-20991201-ZC4F6H2A6XGNMR4AVDQVTWIDRMLKWJ2I5RGSV75CWPKARWILEKE3L2PF264W2RSKYPQJXYZR43ICIYBJCBFJYMWIUMBFV3QKD6QUAAQ")
PUB_TEST = "03a107bff3ce10be1d70dd18e74bc09967e4d6309ba50d5f1ddc8664125531b8"


def test_cle_v4_signee_par_le_portail_acceptee(lic, monkeypatch):
    import kis_license_client as kc
    monkeypatch.setattr(kc, "PUBLIC_KEYS", (PUB_TEST,))
    assert lic.PROFIL.key_product_code == "KIS_PLANNER"
    assert lic.save_license(CLE_V4) is True and lic.check_license() is True


def test_cle_v4_d_un_autre_appareil_refusee(lic, monkeypatch):
    import kis_license_client as kc
    monkeypatch.setattr(kc, "PUBLIC_KEYS", (PUB_TEST,))
    monkeypatch.setenv("KIS_ANDROID_ID", "autre")
    assert lic.save_license(CLE_V4) is False


def test_l_application_annonce_la_v4():
    import kis_license_client as kc
    assert kc.best_key_version(importlib.import_module("licence_utils").PROFIL) == 4


def test_cle_v4_date_modifiee_refusee(lic, monkeypatch):
    import kis_license_client as kc
    monkeypatch.setattr(kc, "PUBLIC_KEYS", (PUB_TEST,))
    assert lic.save_license(CLE_V4)
    data = json.loads(lic.get_license_file().read_text())
    data["expiry"] = "2098-01-01"
    lic.get_license_file().write_text(json.dumps(data))
    assert lic.check_license() is False


def test_cle_v4_permanente_ou_longue_duree_info(lic, monkeypatch):
    import kis_license_client as kc
    monkeypatch.setattr(kc, "PUBLIC_KEYS", (PUB_TEST,))
    assert lic.save_license(CLE_V4) and lic.get_license_info()["expire"] == "2099-12-01"
