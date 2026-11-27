import os
import json
import hashlib
from datetime import datetime, timedelta
from pathlib import Path

# =========================
# CONFIG
# =========================

# La lecture des clés et le secret partagé sont dans kis_license_client.py (commun à tous les logiciels KIS,
# copie du dépôt du portail : ne pas le modifier ici). Planner n'a pas d'éditions : format historique seul.
from kis_license_client import KeyInvalid, Profile, SECRET, best_key_version, parse_key, signature

# key_product_code : produit signé dans les clés v4 (signature Ed25519 du portail).
PROFIL = Profile(product="KIS Planner", app_dir="KIS Planner", license_file="licence.dat",
                 key_product_code="KIS_PLANNER")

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

def check_license():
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
            info = parse_key(key, PROFIL, get_machine_id())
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

def save_clock(key):
    clock_file = get_clock_file()
    data = {
        "last_date": datetime.now().strftime("%Y-%m-%d"),
        "fingerprint": generate_license_fingerprint(key)
    }
    clock_file.write_text(json.dumps(data))

# =========================
# GESTION LICENCE
# =========================

def save_license(key):
    """Valide et enregistre une clé."""
    try:
        try:
            info = parse_key(key, PROFIL, get_machine_id())
        except KeyInvalid:
            return False
        expiry_date = datetime.strptime(info["expires"], "%Y-%m-%d")

        data = {
            "key": key,
            "expiry": expiry_date.strftime("%Y-%m-%d")
        }
        get_license_file().write_text(json.dumps(data))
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

        try:
            days = parse_key(key, PROFIL, get_machine_id())["days"]
        except KeyInvalid:
            days = 0

        if days >= 9999:
            licence_type = "Permanente"
        else:
            licence_type = f"Commerciale ({days} jours)"

        return {
            "type": licence_type,
            "expire": expiry_str, # Format YYYY-MM-DD
            "jours": get_remaining_days()
        }
    except:
        return {"type": "Invalide", "expire": None, "jours": 0}
