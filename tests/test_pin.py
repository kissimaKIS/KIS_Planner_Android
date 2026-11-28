"""Code PIN optionnel : verrouille l'application, limite les essais, se retire avec le code."""
import time

import pytest
from django.urls import reverse

from core.models import ParametresEntreprise


def definir_pin(client, pin="1234"):
    r = client.post(reverse("code_pin"), {"action": "enregistrer", "nouveau": pin, "confirmation": pin})
    assert r.status_code == 302
    return r


def test_sans_pin_rien_ne_change(gerant):
    assert gerant.get(reverse("dashboard")).status_code == 200


def test_pin_enregistre_hache_et_session_courante_deverrouillee(gerant):
    definir_pin(gerant)
    h = ParametresEntreprise.objects.get(pk=1).code_pin_hash
    assert h and "1234" not in h
    assert gerant.get(reverse("dashboard")).status_code == 200


def test_nouvelle_session_verrouillee_puis_deverrouillee(gerant, client):
    definir_pin(gerant)
    s = gerant.session
    del s["pin_derniere_activite"]
    s.save()
    r = gerant.get(reverse("dashboard"))
    assert r.status_code == 302 and r.url.startswith("/verrou/")
    assert gerant.post(reverse("verrou"), {"pin": "0000"}).status_code == 200      # mauvais code
    r = gerant.post(reverse("verrou"), {"pin": "1234", "next": "/dashboard/"})
    assert r.status_code == 302
    assert gerant.get(reverse("dashboard")).status_code == 200


def test_reverrouillage_apres_inactivite(gerant):
    definir_pin(gerant)
    s = gerant.session
    s["pin_derniere_activite"] = time.time() - 301
    s.save()
    assert gerant.get(reverse("dashboard")).status_code == 302


def test_pause_apres_trop_d_essais(gerant):
    definir_pin(gerant)
    s = gerant.session
    del s["pin_derniere_activite"]
    s.save()
    for _ in range(5):
        gerant.post(reverse("verrou"), {"pin": "0000"})
    page = gerant.post(reverse("verrou"), {"pin": "1234"}).content.decode()   # même le bon code est refusé
    assert "Réessayez dans" in page


def test_htmx_verrouille_renvoie_une_redirection_htmx(gerant):
    definir_pin(gerant)
    s = gerant.session
    del s["pin_derniere_activite"]
    s.save()
    r = gerant.get(reverse("dashboard"), HTTP_HX_REQUEST="true")
    assert r.status_code == 204 and r["HX-Redirect"] == "/verrou/"


def test_pin_invalide_refuse(gerant):
    for mauvais in ("12", "abcd", "123456789"):
        r = gerant.post(reverse("code_pin"), {"action": "enregistrer", "nouveau": mauvais, "confirmation": mauvais})
        assert r.status_code == 200
    assert not ParametresEntreprise.objects.get(pk=1).code_pin_hash


def test_retirer_exige_le_code_actuel(gerant):
    definir_pin(gerant)
    gerant.post(reverse("code_pin"), {"action": "retirer", "actuel": "9999"})
    assert ParametresEntreprise.objects.get(pk=1).code_pin_hash
    gerant.post(reverse("code_pin"), {"action": "retirer", "actuel": "1234"})
    assert not ParametresEntreprise.objects.get(pk=1).code_pin_hash


def test_redirection_apres_deverrouillage_reste_locale(gerant):
    definir_pin(gerant)
    s = gerant.session
    del s["pin_derniere_activite"]
    s.save()
    r = gerant.post(reverse("verrou"), {"pin": "1234", "next": "//evil.example"})
    assert r.status_code == 302 and r.url == "/"


def test_ecran_de_verrou_s_affiche_pour_un_utilisateur_connecte(gerant):
    """Régression : base.html n'affiche `login_content` que pour un utilisateur non connecté."""
    definir_pin(gerant)
    s = gerant.session
    del s["pin_derniere_activite"]
    s.save()
    page = gerant.get(reverse("verrou")).content.decode()
    assert "KIS Planner est verrouillé" in page and 'name="pin"' in page
