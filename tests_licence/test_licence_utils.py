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


def test_type_de_licence_sans_duree_trompeuse(lic, monkeypatch):
    """La clé porte la durée facturée (360 j) : le type affiché ne doit pas la montrer à côté d'une échéance
    qui donne un autre nombre de jours restants (« Commerciale (30 jours) » + « 119 jours restants »)."""
    import kis_license_client as kc
    monkeypatch.setattr(kc, "PUBLIC_KEYS", (PUB_TEST,))
    lic.save_license(CLE_V4)
    assert lic.get_license_info()["type"] == "Commerciale"


# ---------------------------------------------------------------- renouvellement sans ressaisie + rappel
# Clés de test signées avec la clé de test (graine 0..31), pour la machine « abc ».
CLE_COURTE = "KIS-V4-SUB-0-S1-30-20990601-EDOORKZKJZ5GTMHKWAY7RTEUFXQBPHS6SA26L7RMTU6CQKUL7WA3DCY37XQJ7OE47NTXVIVOQYB6RM66K7LITQPWRYKGQJTKM5WIKBI"
CLE_PERM = "KIS-V4-PER-0-S1-99999-20991231-EYT4QCEM36I3EQAEVF3OHFFNKFZZQBQXVCAZGS22INZTII4YMUFUYAA2KLSEYP7FXQUYMSWRWEBDLCIQ4G7IAEWHSRZ2AWQWVQ7BSCQ"


@pytest.fixture
def portail(lic, monkeypatch):
    """Portail simulé : portail.repond(...) fixe la réponse ; les demandes reçues sont dans portail.appels."""
    import kis_license_client as kc
    monkeypatch.setattr(kc, "PUBLIC_KEYS", (PUB_TEST,))

    class Portail:
        appels = []
        reponse = {"status": "pending"}

        def repond(self, **r):
            self.reponse = r

    p = Portail()
    p.appels = []

    def faux_post(payload, url=None, timeout=15):
        p.appels.append(payload)
        return p.reponse
    monkeypatch.setattr(kc, "post", faux_post)
    p.lic = lic
    return p


def _expiry(lic):
    return json.loads(lic.get_license_file().read_text())["expiry"]


def test_renouvellement_remplace_la_licence_par_la_cle_plus_lointaine(portail):
    lic = portail.lic
    assert lic.save_license(CLE_COURTE) and _expiry(lic) == "2099-06-01"
    lic.memoriser_identite("Moussa Traoré", "70000000")
    portail.repond(status="success", licence=CLE_V4)
    r = lic.renouveler()
    assert (r["status"], r["expires"]) == ("renewed", "2099-12-01")
    assert _expiry(lic) == "2099-12-01" and lic.check_license() is True


def test_la_demande_reutilise_l_identite_memorisee(portail):
    lic = portail.lic
    lic.memoriser_identite("Moussa Traoré", "70000000")
    lic.renouveler()
    d = portail.appels[-1]
    assert (d["nom"], d["telephone"], d["produit"], d["machine_id"], d["key_version"]) == \
        ("Moussa Traoré", "70000000", "KIS Planner", "abc", 4)


def test_meme_echeance_rien_n_est_reecrit(portail):
    lic = portail.lic
    lic.save_license(CLE_COURTE)
    lic.memoriser_identite("Moussa", "7000")
    portail.repond(status="success", licence=CLE_COURTE)
    assert lic.renouveler()["status"] == "unchanged" and _expiry(lic) == "2099-06-01"


def test_jamais_de_recul_d_echeance(portail):
    lic = portail.lic
    lic.save_license(CLE_V4)
    lic.memoriser_identite("Moussa", "7000")
    portail.repond(status="success", licence=CLE_COURTE)
    assert lic.renouveler()["status"] == "unchanged" and _expiry(lic) == "2099-12-01"


def test_paiement_pas_encore_enregistre_ou_hors_ligne_la_licence_reste(portail):
    lic = portail.lic
    lic.save_license(CLE_COURTE)
    lic.memoriser_identite("Moussa", "7000")
    portail.repond(status="pending")
    assert lic.renouveler()["status"] == "pending"
    portail.repond(status="error", offline=True, message="x")
    assert lic.renouveler()["status"] == "offline"
    assert _expiry(lic) == "2099-06-01" and lic.check_license() is True


def test_identite_demandee_une_seule_fois_pour_une_licence_deja_activee(portail):
    lic = portail.lic
    lic.save_license(CLE_COURTE)
    assert lic.identite_connue() is False
    assert lic.renouveler()["status"] == "identity_missing" and portail.appels == []
    portail.repond(status="pending")
    assert lic.renouveler("Moussa", "7000")["status"] == "pending"
    assert lic.identite_connue() is True
    portail.appels.clear()
    lic.renouveler()                                               # plus rien à saisir
    assert portail.appels[-1]["nom"] == "Moussa"


def test_rappel_dans_les_15_derniers_jours(portail):
    lic = portail.lic
    lic.save_license(CLE_COURTE)

    def echeance_dans(jours):
        data = json.loads(lic.get_license_file().read_text())
        data["expiry"] = (datetime.now() + timedelta(days=jours)).strftime("%Y-%m-%d")
        lic.get_license_file().write_text(json.dumps(data))
    echeance_dans(40)
    assert lic.rappel_licence() == ""
    echeance_dans(5)
    assert "5 jours" in lic.rappel_licence()
    echeance_dans(1)
    assert "demain" in lic.rappel_licence()
    echeance_dans(-2)
    assert "expiré" in lic.rappel_licence()


def test_pas_de_rappel_pour_une_licence_permanente_ou_absente(portail):
    lic = portail.lic
    assert lic.rappel_licence() == ""
    assert lic.save_license(CLE_PERM) and lic.rappel_licence() == ""

