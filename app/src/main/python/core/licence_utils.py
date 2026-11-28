import os
import json
import time
import hashlib
from datetime import datetime, timedelta
from pathlib import Path

# =========================
# CONFIG
# =========================

# La lecture des clés et le secret partagé sont dans kis_license_client.py (commun à tous les logiciels KIS,
# copie du dépôt du portail : ne pas le modifier ici). Planner n'a pas d'éditions : format historique seul.
import kis_license_client as kc
from kis_license_client import KeyInvalid, Profile, SECRET, best_key_version, parse_key, signature

# key_product_code : produit signé dans les clés v4 (signature Ed25519 du portail).
PROFIL = Profile(product="KIS Planner", app_dir="KIS Planner", license_file="licence.dat",
                 key_product_code="KIS_PLANNER")


def _lire_cle(key):
    """Lit une clé et n'accepte QUE le format v4, signé Ed25519 par le portail.

    Les formats v1 à v3 reposent sur un secret partagé présent dans toutes les applications : quiconque
    lit l'APK peut fabriquer une clé valide. Seule une signature Ed25519 ne peut pas être forgée, car
    l'application ne contient que la clé publique. Lève KeyInvalid pour toute autre clé."""
    info = parse_key(key, PROFIL, get_machine_id())
    if info.get("version") != 4:
        raise KeyInvalid("Cette version de KIS Planner n'accepte que les clés signées v4. "
                         "Demandez une nouvelle clé d'activation.")
    return info

def get_data_dir():
    return Path(os.environ.get("KIS_DATA_DIR", "."))

def get_license_file():
    return get_data_dir() / "licence.dat"

def get_clock_file():
    return get_data_dir() / "sys_cache.bin"

# =========================
# MACHINE ID (Android)
# =========================

def get_machine_id():
    """Récupère l'ID Android passé par Kotlin."""
    return os.environ.get("KIS_ANDROID_ID", "unknown")

def get_display_id():
    """Identifiant complet à envoyer pour activation."""
    return get_machine_id().upper()

# =========================
# SIGNATURE
# =========================

def generate_signature(machine, days, expiry_str):
    return signature(machine, days, expiry_str)

def generate_license_fingerprint(key):
    raw = key + SECRET
    return hashlib.sha256(raw.encode()).hexdigest()

# =========================
# CHECK LICENCE
# =========================

def _verifier_licence():
    license_file = get_license_file()
    clock_file = get_clock_file()

    if not license_file.exists():
        return False

    try:
        data = json.loads(license_file.read_text())
        key = data.get("key")
        expiry_date = datetime.strptime(data.get("expiry"), "%Y-%m-%d")

        # 1. Vérification date expiration
        if datetime.now() > expiry_date:
            return False

        # 2-4. Lecture de la clé (historique KIS-XXXX-XXXX-DAYS-YYYYMMDD ou v4 signée Ed25519) :
        # le format, la signature pour cette machine et la date sont vérifiés par le module commun.
        try:
            info = _lire_cle(key)
        except KeyInvalid:
            return False

        # 3. Cohérence entre la date du fichier et celle de la clé
        if expiry_date.strftime("%Y-%m-%d") != info["expires"]:
            return False

        # 5. Protection horloge (optionnel sur Android mais recommandé)
        if clock_file.exists():
            try:
                cache = json.loads(clock_file.read_text())
                last_date_str = cache.get("last_date")
                if last_date_str:
                    last_date = datetime.strptime(last_date_str, "%Y-%m-%d")
                    if datetime.now() < last_date:
                        print("ALERTE: Retour en arrière de l'horloge détecté")
                        return False

                # Vérification empreinte
                saved_fp = cache.get("fingerprint")
                if saved_fp and saved_fp != generate_license_fingerprint(key):
                    return False
            except:
                pass

        # Mise à jour de l'horloge
        save_clock(key)

        return True

    except Exception as e:
        print("ERREUR CHECK LICENSE:", e)
        return False


# =========================
# CACHE DE VÉRIFICATION
# =========================
# check_license() est appelée par le middleware à CHAQUE requête HTTP. Un résultat positif est
# gardé 60 s, mais seulement tant que le fichier de licence n'a pas changé (date de modification
# et taille) : supprimer ou remplacer la licence est donc pris en compte immédiatement.

DUREE_CACHE_SECONDES = 60
_CACHE = {"jusqua": 0.0, "signature": None}


def _signature_licence():
    try:
        st = get_license_file().stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _invalider_cache():
    _CACHE["jusqua"] = 0.0
    _CACHE["signature"] = None


def check_license():
    signature = _signature_licence()
    maintenant = time.monotonic()
    if signature is not None and signature == _CACHE["signature"] and maintenant < _CACHE["jusqua"]:
        return True
    ok = _verifier_licence()
    if ok:
        _CACHE["signature"] = signature
        _CACHE["jusqua"] = maintenant + DUREE_CACHE_SECONDES
    else:
        _invalider_cache()
    return ok

def save_clock(key):
    clock_file = get_clock_file()
    data = {
        "last_date": datetime.now().strftime("%Y-%m-%d"),
        "fingerprint": generate_license_fingerprint(key)
    }
    # Pas de réécriture inutile : cette fonction est appelée à chaque vérification.
    try:
        if json.loads(clock_file.read_text()) == data:
            return
    except Exception:
        pass
    clock_file.write_text(json.dumps(data))

# =========================
# GESTION LICENCE
# =========================

def save_license(key):
    """Valide et enregistre une clé."""
    try:
        try:
            info = _lire_cle(key)
        except KeyInvalid:
            return False
        expiry_date = datetime.strptime(info["expires"], "%Y-%m-%d")

        data = {
            "key": key,
            "expiry": expiry_date.strftime("%Y-%m-%d")
        }
        get_license_file().write_text(json.dumps(data))
        _invalider_cache()
        save_clock(key)
        return True
    except:
        return False

def get_remaining_days():
    """Calcule le nombre de jours restants avant expiration."""
    license_file = get_license_file()
    if not license_file.exists():
        return 0
    try:
        data = json.loads(license_file.read_text())
        expiry = datetime.strptime(data["expiry"], "%Y-%m-%d")
        delta = (expiry - datetime.now()).days
        return max(delta, 0)
    except:
        return 0

def get_license_info():
    """Retourne un dictionnaire avec les détails de la licence pour l'affichage."""
    license_file = get_license_file()
    if not license_file.exists():
        return {"type": "Aucune", "expire": None, "jours": 0}

    try:
        data = json.loads(license_file.read_text())
        key = data.get("key", "")
        expiry_str = data.get("expiry")

        # Le nombre de jours inscrit dans la clé est la durée de la période facturée (30 jours...), pas le
        # temps restant : l'afficher à côté de l'échéance donnait « Commerciale (30 jours) » + « 119 jours
        # restants ». Le type ne dit donc que Permanente / Commerciale ; l'échéance est affichée à part.
        try:
            info_cle = _lire_cle(key)
            days = info_cle["days"]
            permanente = days >= 9999 or info_cle.get("kind") == "PER"
        except KeyInvalid:
            permanente = False

        licence_type = "Permanente" if permanente else "Commerciale"

        return {
            "type": licence_type,
            "expire": expiry_str, # Format YYYY-MM-DD
            "jours": get_remaining_days()
        }
    except:
        return {"type": "Invalide", "expire": None, "jours": 0}


# =========================
# RENOUVELLEMENT SANS RESSAISIE + RAPPEL D'ÉCHÉANCE
# =========================
# Le client renouvelle en dehors de l'application (il contacte KIS, paie, KIS enregistre le paiement sur le
# portail). L'application ne connaît la nouvelle échéance qu'en redemandant sa clé : le bouton « Renouveler »
# le fait en un clic avec le nom et le téléphone mémorisés à la première activation. Le bouton marche même
# tant que la licence est valide, et la licence actuelle n'est remplacée que par une clé plus lointaine.

def get_identity_file():
    return get_data_dir() / "identite.json"


def memoriser_identite(nom, telephone):
    kc.save_identity(get_identity_file(), nom, telephone)


def identite_connue():
    return kc.load_identity(get_identity_file()) is not None


def get_expiry():
    """Échéance enregistrée (AAAA-MM-JJ) ou None."""
    try:
        return json.loads(get_license_file().read_text()).get("expiry")
    except Exception:
        return None


def renouveler(nom=None, telephone=None):
    """Redemande la clé au portail. `nom` et `telephone` ne servent que si l'identité n'est pas encore mémorisée
    (licence activée avant cette mise à jour) : elle l'est alors une fois pour toutes. Retourne le dict de
    kc.renew : status (renewed, unchanged, pending, offline, identity_missing, conflict, error) et message."""
    if not identite_connue() and nom and telephone:
        memoriser_identite(nom, telephone)
    return kc.renew(PROFIL, kc.load_identity(get_identity_file()), save_license, current_expires=get_expiry(),
                    key_version=best_key_version(PROFIL), machine=get_machine_id())


def rappel_licence():
    """Texte du rappel d'échéance (15 derniers jours, ou licence expirée) ; « » pour une licence permanente,
    lointaine ou absente. Jours comptés sur les dates calendaires : l'application se verrouille au début du
    jour d'échéance, donc « expire demain » veut dire : dernier jour d'utilisation = aujourd'hui."""
    info = get_license_info()
    if info["type"] in ("Aucune", "Invalide", "Permanente") or not info["expire"]:
        return ""
    try:
        reste = (datetime.strptime(info["expire"], "%Y-%m-%d").date() - datetime.now().date()).days
    except ValueError:
        return ""
    return kc.reminder_message(reste)

