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


def test_cle_valide_enregistree_et_reconnue(lic):
    k = cle(lic.get_machine_id(), 30, datetime.now() + timedelta(days=30))
    assert lic.save_license(k) is True and lic.check_license() is True


def test_cle_d_un_autre_appareil_refusee(lic):
    assert lic.save_license(cle("999", 30, datetime.now() + timedelta(days=30))) is False
    assert lic.check_license() is False


def test_permanente(lic):
    assert lic.save_license(cle(lic.get_machine_id(), 99999, datetime(2099, 12, 31)))
    assert lic.get_license_info()["type"] == "Permanente"


def test_date_modifiee_refusee(lic):
    lic.save_license(cle(lic.get_machine_id(), 30, datetime.now() + timedelta(days=30)))
    data = json.loads(lic.get_license_file().read_text())
    data["expiry"] = (datetime.now() + timedelta(days=900)).strftime("%Y-%m-%d")
    lic.get_license_file().write_text(json.dumps(data))
    assert lic.check_license() is False


def test_texte_quelconque_refuse(lic):
    assert lic.save_license("n'importe quoi") is False
