"""Le logo est un fichier hors base : il doit survivre à une restauration après réinstallation."""
import pytest
from django.core.files.base import ContentFile

from core.models import ParametresEntreprise

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 50


@pytest.fixture
def params(db, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"
    p = ParametresEntreprise.get_instance()
    p.logo.save("logo.png", ContentFile(PNG), save=False)
    p.save()
    return p


def test_logo_copie_dans_la_base(params):
    assert bytes(ParametresEntreprise.objects.get(pk=1).logo_donnees) == PNG


def test_logo_recree_apres_restauration(params):
    fichier = params.logo.path
    import os
    os.remove(fichier)  # réinstallation : le fichier a disparu, la base le référence encore
    assert ParametresEntreprise.reparer_logo() is True
    assert open(fichier, "rb").read() == PNG
    assert ParametresEntreprise.reparer_logo() is False  # rien à refaire


def test_synchroniser_logo_ancienne_base(params):
    ParametresEntreprise.objects.filter(pk=1).update(logo_donnees=None)
    ParametresEntreprise.synchroniser_logo()
    assert bytes(ParametresEntreprise.objects.get(pk=1).logo_donnees) == PNG


def test_retrait_du_logo_vide_la_copie(params):
    params.logo = None
    params.save()
    assert ParametresEntreprise.objects.get(pk=1).logo_donnees in (None, b"")
