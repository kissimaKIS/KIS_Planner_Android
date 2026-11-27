"""kis_license_client — client commun du portail de licences KIS (kissima.pythonanywhere.com).

UN SEUL fichier, Python standard uniquement (rien à installer, sans souci avec PyInstaller). Chaque
application KIS en reçoit une copie (voir tools/sync_client.py dans le dépôt du portail) et lui fournit
un Profile : nom du produit, dossier et fichiers de stockage, codes courts d'édition de ses clés.

Ce que le module fait, de la même façon pour tous les logiciels :
    - envoyer une demande d'activation au portail et normaliser les erreurs (post, build_payload) ;
    - vérifier la signature d'une clé reçue (parse_key) : formats historique, v2 (édition) et v3 (série) ;
    - lire et écrire le fichier local de licence et la demande en attente (read_json, write_json, pending_*).

Ce qu'il ne fait PAS : tout ce qui est propre à un logiciel (limites par édition, écrans, liens avec la
base de l'application). Cela reste dans l'application, au-dessus du module.

Le fichier d'origine est dans le dépôt kis_licences_portail ; ses tests de contrat vérifient qu'il lit les
clés que le vrai portail fabrique. Ne le modifiez pas dans une application : modifiez l'original, puis
recopiez-le (le numéro de version ci-dessous dit quelle copie vous avez).
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from urllib import error, request

__version__ = "1.1.0"

DEFAULT_API_URL = "https://kissima.pythonanywhere.com/api/v1/activate/"
API_URL = os.getenv("KIS_LICENSE_API_URL", DEFAULT_API_URL)

# Secret partagé qui signe les clés (voir le plan du serveur : il sera remplacé par une signature
# asymétrique, où l'application ne contiendra qu'une clé de vérification). Il est défini ICI SEULEMENT.
SECRET = "KIS_SECRET_2026"

DAYS_MAPPING = {"30_DAYS": 30, "90_DAYS": 90, "180_DAYS": 180, "360_DAYS": 360, "PERMANENT": 99999}

# Réponses d'erreur HTTP du portail qui portent un « status » exploitable : transmises telles quelles.
PORTAL_STATUSES = ("conflict", "pending", "edition_pending", "update_required")


class KeyInvalid(ValueError):
    """Clé de licence invalide (format, paramètres ou signature)."""


@dataclass(frozen=True)
class Profile:
    """Ce qui distingue un logiciel KIS d'un autre pour le client de licence."""
    product: str                                   # libellé envoyé au portail, ex. « KIS Pointage »
    app_dir: str                                   # dossier de configuration, ex. « KIS Pointage »
    license_file: str                              # fichier de licence, ex. « licence-centrale.json »
    request_file: str | None = None                # demande en attente, ex. « licence-demande.json »
    key_product_code: str | None = None            # produit signé dans les clés v2, ex. « KIS_POINTAGE »
    key_editions: dict = field(default_factory=dict)  # code court de la clé -> code d'édition du portail
    reads_series: bool = False                     # sait lire les clés v3 (série de version)
    accepts_undated_keys: bool = False             # accepte l'ancien format KIS-XXXX-XXXX-JOURS (sans date)


# ------------------------------------------------------------------ identité de la machine
def machine_id() -> str:
    return str(uuid.getnode())


# ------------------------------------------------------------------------------ signature
def signature(machine, days, expiry, product_code=None, edition_code=None, serie=1) -> str:
    """Signature d'une clé. Sans édition : format historique. Avec édition : produit et édition signés ;
    une clé de série 2 ou plus signe aussi sa série (la série 1 garde la signature d'avant)."""
    if edition_code:
        raw = str(machine).strip().upper() + SECRET + str(days) + str(expiry) + f"{product_code}:{edition_code}"
        if serie and int(serie) > 1:
            raw += f":S{int(serie)}"
    else:
        raw = str(machine) + SECRET + str(days) + str(expiry or "")
    return hashlib.sha256(raw.encode()).hexdigest()[:8].upper()


def parse_key(key, profile: Profile, machine: str | None = None) -> dict:
    """Vérifie une clé pour cette machine.

    Retourne {"days", "expires" (AAAA-MM-JJ ou None), "kind" ('SUB'/'PER'/None), "serie", "edition"}.
    « edition » est le code d'édition du portail, présent seulement pour une clé v2/v3.
    Lève KeyInvalid si le format, les paramètres ou la signature ne conviennent pas.
    """
    parts = str(key or "").strip().upper().split("-")
    kind = edition_code = None
    serie = 1
    if len(parts) == 7 and parts[0] == "KIS":                       # v2 : KIS-TYPE-ED-SIG-SIG-JOURS-ÉCHÉANCE
        if parts[1] not in ("SUB", "PER") or parts[2] not in profile.key_editions:
            raise KeyInvalid("Clé de licence reçue dans un format invalide.")
        kind, edition_code = parts[1], parts[2]
        sig, days_part, expiry = parts[3] + parts[4], parts[5], parts[6]
    elif (len(parts) == 8 and parts[0] == "KIS" and profile.reads_series       # v3 : … -S<série>-…
          and parts[3][:1] == "S" and parts[3][1:].isdigit()):
        if parts[1] not in ("SUB", "PER") or parts[2] not in profile.key_editions:
            raise KeyInvalid("Clé de licence reçue dans un format invalide.")
        kind, edition_code, serie = parts[1], parts[2], int(parts[3][1:])
        sig, days_part, expiry = parts[4] + parts[5], parts[6], parts[7]
    elif len(parts) == 5 and parts[0] == "KIS":                    # historique : KIS-SIG-SIG-JOURS-ÉCHÉANCE
        sig, days_part, expiry = parts[1] + parts[2], parts[3], parts[4]
    elif len(parts) == 4 and parts[0] == "KIS" and profile.accepts_undated_keys:   # très ancien : sans date
        sig, days_part, expiry = parts[1] + parts[2], parts[3], None
    else:
        raise KeyInvalid("Clé de licence reçue dans un format invalide.")
    try:
        days = int(days_part)
        if expiry is not None:
            datetime.strptime(expiry, "%Y%m%d")
    except (ValueError, TypeError):
        raise KeyInvalid("Clé de licence reçue avec des paramètres invalides.")
    expected = signature(machine or machine_id(), days, expiry, profile.key_product_code, edition_code, serie)
    if sig != expected:
        raise KeyInvalid("La clé retournée par le serveur n'est pas valide pour cet ordinateur.")
    result = {
        "days": days,
        "expires": datetime.strptime(expiry, "%Y%m%d").date().isoformat() if expiry else None,
        "kind": kind,
        "serie": serie,
    }
    if edition_code:
        result["edition"] = profile.key_editions[edition_code]
    return result


# ----------------------------------------------------------------------- stockage local
def config_dir(profile: Profile) -> Path:
    root = os.getenv("APPDATA") if os.name == "nt" else os.getenv("XDG_CONFIG_HOME")
    if not root:
        root = str(Path.home() / ("AppData/Roaming" if os.name == "nt" else ".config"))
    return Path(root) / profile.app_dir


def license_path(profile: Profile) -> Path:
    return config_dir(profile) / profile.license_file


def request_path(profile: Profile) -> Path:
    if not profile.request_file:
        raise ValueError("Ce profil n'a pas de fichier de demande en attente.")
    return config_dir(profile) / profile.request_file


def read_json(path: Path):
    """Contenu JSON du fichier, ou None s'il est absent ou illisible."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None


def write_json(path: Path, data, indent: int | None = 2) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=indent), encoding="utf-8")


# ------------------------------------------------- demande en attente (paiement pas encore confirmé)
def pending_get(path, valid=None):
    """{"edition", "depuis"} de la demande en cours (fichier `path`), ou None. `valid` : éditions admises."""
    data = read_json(path)
    if isinstance(data, dict) and data.get("edition") and (valid is None or data["edition"] in valid):
        return data
    return None


def pending_note(path, edition: str) -> None:
    """Note la demande ; la date de début est conservée si la même édition est déjà en attente."""
    try:
        ancienne = pending_get(path)
        depuis = (ancienne["depuis"] if ancienne and ancienne.get("edition") == edition and ancienne.get("depuis")
                  else date.today().isoformat())
        write_json(path, {"edition": edition, "depuis": depuis}, indent=None)
    except OSError:
        pass


def pending_clear(path) -> None:
    try:
        Path(path).unlink()
    except OSError:
        pass


# ------------------------------------------------------------------------------ réseau
def post(payload: dict, url: str | None = None, timeout: int = 15) -> dict:
    """Envoie la demande au portail. Ne lève jamais : retourne toujours un dict avec un « status ».

    - réponse du portail : transmise (success, pending, edition_pending…) ;
    - erreur HTTP portant un status connu (conflict, update_required…) : transmise telle quelle ;
    - autre erreur : {"status": "error", "message": ...} ; « offline » vaut True si le serveur est injoignable.
    """
    body = json.dumps(payload).encode("utf-8")
    req = request.Request(url or API_URL, data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except error.HTTPError as exc:
        try:
            data = json.loads(exc.read().decode("utf-8"))
        except Exception:
            data = {}
        if isinstance(data, dict) and data.get("status") in PORTAL_STATUSES:
            return data
        message = data.get("detail") or data.get("message") if isinstance(data, dict) else None
        if not message and isinstance(data, dict) and data:
            # erreurs du serializer : {"produit": ["..."], "telephone": ["..."]}
            message = " ".join(
                f"{k} : {' '.join(map(str, v)) if isinstance(v, (list, tuple)) else v}" for k, v in data.items()
            )
        return {"status": "error", "message": message or "Le serveur de licences a refusé la demande."}
    except error.URLError:
        return {"status": "error", "offline": True, "message": "Connexion impossible avec le serveur central KIS."}
    except TimeoutError:
        return {"status": "error", "offline": True, "message": "Le serveur central KIS met trop de temps à répondre."}
    except Exception as exc:
        return {"status": "error", "message": f"Anomalie de connexion : {exc}"}


def build_payload(profile: Profile, nom: str, telephone: str, email: str | None = None,
                  edition: str | None = None, machine: str | None = None, key_version: int = 2,
                  code_client: str | None = None) -> dict:
    """Corps de la demande d'activation. `edition` : code d'édition du portail (ex. « PRO »).
    `code_client` : code remis par KIS, qui prouve qu'un nouvel établissement appartient au client (pack)."""
    payload = {
        "machine_id": machine or machine_id(),
        "nom": str(nom or "").strip(),
        "telephone": str(telephone or "").strip(),
        "produit": profile.product,
    }
    if edition:
        payload["edition"] = edition
    if key_version:
        payload["key_version"] = key_version      # 2 : l'application sait lire une clé avec produit et édition
    if profile.reads_series:
        payload["supports_series"] = True         # elle sait lire la série de version dans la clé
    email = str(email or "").strip()
    if email:
        payload["email"] = email
    code_client = str(code_client or "").strip()
    if code_client:
        payload["code_client"] = code_client
    return payload


def request_activation(profile: Profile, nom, telephone, email=None, edition=None, machine=None,
                       key_version: int = 2, url: str | None = None, code_client: str | None = None) -> dict:
    """Demande (ou renouvelle, ou change) la licence auprès du portail ; retourne sa réponse normalisée."""
    return post(build_payload(profile, nom, telephone, email, edition, machine, key_version, code_client), url=url)


# ------------------------------------------------------------------------ tâche de fond
def start_periodic(task, every_seconds: int = 6 * 3600, name: str = "kis-licence", on_error=None):
    """Lance `task()` immédiatement puis toutes les `every_seconds`, dans un fil secondaire sans blocage."""
    def run():
        import time
        while True:
            try:
                task()
            except Exception as exc:
                if on_error:
                    on_error(exc)
            time.sleep(every_seconds)

    thread = threading.Thread(target=run, name=name, daemon=True)
    thread.start()
    return thread
