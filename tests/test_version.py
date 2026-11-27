"""La version affichée et celle de l'APK ne doivent jamais diverger."""
import re
from pathlib import Path

from django.conf import settings

RACINE = Path(__file__).resolve().parents[1]


def test_build_gradle_coherent_avec_settings():
    gradle = (RACINE / "app" / "build.gradle").read_text(encoding="utf-8")
    assert int(re.search(r"versionCode\s+(\d+)", gradle).group(1)) == settings.APP_BUILD
    assert re.search(r'versionName\s+"([^"]+)"', gradle).group(1) == settings.APP_VERSION


def test_version_affichee_dans_a_propos_et_connexion(gerant):
    from django.template.loader import render_to_string
    assert settings.APP_VERSION in gerant.get("/parametres/a-propos/").content.decode()
    page = render_to_string("auth/connexion.html", {"app_version": settings.APP_VERSION})
    assert f"v{settings.APP_VERSION}" in page
