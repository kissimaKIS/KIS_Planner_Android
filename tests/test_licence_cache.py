"""Lot 1 : le cache de check_license ne doit jamais masquer un changement de fichier."""
import hashlib
import importlib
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


def test_suppression_du_fichier_licence_invalide_le_cache(lic):
    fin = datetime.now() + timedelta(days=30)
    assert lic.save_license(cle("abc", 30, fin))
    assert lic.check_license() is True
    assert lic.check_license() is True  # servi par le cache
    lic.get_license_file().unlink()
    assert lic.check_license() is False


def test_nouvelle_licence_prise_en_compte_immediatement(lic):
    fin = datetime.now() + timedelta(days=30)
    assert lic.check_license() is False
    assert lic.save_license(cle("abc", 30, fin))
    assert lic.check_license() is True
