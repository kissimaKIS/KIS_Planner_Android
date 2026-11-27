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


# Clé v4 de test (machine « abc », échéance 2099), signée par une clé de test et non par le portail.
CLE_V4 = "KIS-V4-SUB-0-S1-360-20991201-ZC4F6H2A6XGNMR4AVDQVTWIDRMLKWJ2I5RGSV75CWPKARWILEKE3L2PF264W2RSKYPQJXYZR43ICIYBJCBFJYMWIUMBFV3QKD6QUAAQ"
PUB_TEST = "03a107bff3ce10be1d70dd18e74bc09967e4d6309ba50d5f1ddc8664125531b8"


@pytest.fixture
def lic(monkeypatch, tmp_path):
    monkeypatch.setenv("KIS_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("KIS_ANDROID_ID", "abc")
    import kis_license_client as kc
    monkeypatch.setattr(kc, "PUBLIC_KEYS", (PUB_TEST,))
    import licence_utils
    return importlib.reload(licence_utils)


def test_suppression_du_fichier_licence_invalide_le_cache(lic):
    assert lic.save_license(CLE_V4)
    assert lic.check_license() is True
    assert lic.check_license() is True  # servi par le cache
    lic.get_license_file().unlink()
    assert lic.check_license() is False


def test_nouvelle_licence_prise_en_compte_immediatement(lic):
    assert lic.check_license() is False
    assert lic.save_license(CLE_V4)
    assert lic.check_license() is True
