"""
KIS Planner - Sauvegarde / restauration (version Android / SQLite)

Remplace l'ancienne version basée sur pg_dump / pg_restore (PostgreSQL),
incompatible avec Android. Ici, une "sauvegarde" est simplement une
copie du fichier SQLite.
"""

import shutil
from datetime import datetime
from pathlib import Path

from django.conf import settings


def _chemin_db():
    return Path(settings.DATABASES["default"]["NAME"])


def creer_sauvegarde(dossier="manuel"):
    """Copie le fichier SQLite courant vers backups/<dossier>/."""
    backup_dir = Path(settings.DATA_DIR) / "backups" / dossier
    backup_dir.mkdir(parents=True, exist_ok=True)

    horodatage = datetime.now().strftime("%Y%m%d_%H%M%S")
    fichier_backup = backup_dir / f"kis_planner_{horodatage}.sqlite3"

    shutil.copy2(_chemin_db(), fichier_backup)
    return str(fichier_backup)


def creer_sauvegarde_auto():
    backup_dir = Path(settings.DATA_DIR) / "backups" / "auto"
    backup_dir.mkdir(parents=True, exist_ok=True)

    aujourd_hui = datetime.now().strftime("%Y%m%d")
    deja_fait = list(backup_dir.glob(f"kis_planner_{aujourd_hui}_*.sqlite3"))

    if deja_fait:
        return None

    return creer_sauvegarde("auto")


def restaurer_sauvegarde(fichier_backup):
    """Remplace le fichier SQLite courant par la sauvegarde donnée."""
    shutil.copy2(fichier_backup, _chemin_db())
    return True


def nettoyer_anciennes_sauvegardes(nb_max=30):
    backup_root = Path(settings.DATA_DIR) / "backups"
    fichiers = sorted(
        backup_root.rglob("*.sqlite3"),
        key=lambda f: f.stat().st_mtime,
        reverse=True,
    )
    for fichier in fichiers[nb_max:]:
        fichier.unlink()
