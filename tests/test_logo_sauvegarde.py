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


def test_changement_de_logo_par_televersement(params, gerant):
    """Régression : le téléversement d'un nouveau logo plantait (« I/O operation on closed file »)."""
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.urls import reverse
    nouveau = SimpleUploadedFile("nouveau.png", PNG + b"2", content_type="image/png")
    r = gerant.post(reverse("parametres"), {"nom_entreprise": "KIS", "devise": "XOF", "symbole_devise": "F",
                                            "decimales": 0, "validite_devis_jours": 30, "logo": nouveau})
    assert r.status_code in (200, 302)
    p = ParametresEntreprise.objects.get(pk=1)
    assert open(p.logo.path, "rb").read() == PNG + b"2"
    assert bytes(p.logo_donnees) == PNG + b"2"
