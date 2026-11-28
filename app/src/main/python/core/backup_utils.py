"""
KIS Planner - Sauvegarde / restauration (SQLite, Android)

Une sauvegarde est une copie *cohérente* de la base, faite avec l'API de
sauvegarde de SQLite (et non une simple copie de fichier, qui peut être
incohérente si Django écrit au même moment). Les noms de fichiers reçus du
navigateur ne sont jamais utilisés comme chemins : ils sont résolus à
l'intérieur du dossier backups/.
"""

import re
import sqlite3
from datetime import datetime
from pathlib import Path, PurePosixPath

from django.conf import settings
from django.db import connections

DOSSIERS = ("manuel", "auto", "securite_avant_import", "securite_avant_restauration")

# Nombre de copies conservées par dossier (les plus récentes).
RETENTION = {
    "auto": 15,
    "manuel": 30,
    "securite_avant_import": 5,
    "securite_avant_restauration": 5,
}

TABLES_REQUISES = {"core_client", "core_rendezvous", "core_devisfacture"}
_NOM_VALIDE = re.compile(r"^[A-Za-z0-9_.\-]+\.sqlite3$")


class SauvegardeInvalide(Exception):
    """Fichier de sauvegarde introuvable, interdit ou inutilisable."""


def _chemin_db():
    return Path(settings.DATABASES["default"]["NAME"])


def _racine():
    return Path(settings.DATA_DIR) / "backups"


# ─────────────────────────────────────────────
# Copie / validation
# ─────────────────────────────────────────────

def _copier_sqlite(source, destination):
    """Copie cohérente d'une base SQLite vers un nouveau fichier."""
    source, destination = Path(source), Path(destination)
    src = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
    dst = sqlite3.connect(str(destination))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def valider_fichier_sqlite(chemin):
    """Lève SauvegardeInvalide si le fichier n'est pas une base KIS Planner saine."""
    chemin = Path(chemin)
    if not chemin.is_file() or chemin.stat().st_size < 512:
        raise SauvegardeInvalide("Fichier vide ou introuvable.")
    with open(chemin, "rb") as f:
        if f.read(16) != b"SQLite format 3\x00":
            raise SauvegardeInvalide("Ce fichier n'est pas une base SQLite.")
    try:
        con = sqlite3.connect(f"{chemin.resolve().as_uri()}?mode=ro", uri=True)
        try:
            if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise SauvegardeInvalide("La base est endommagée (contrôle d'intégrité en échec).")
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            con.close()
    except sqlite3.DatabaseError as e:
        raise SauvegardeInvalide(f"Base illisible : {e}")
    manquantes = TABLES_REQUISES - tables
    if manquantes:
        raise SauvegardeInvalide("Ce fichier n'est pas une sauvegarde KIS Planner (tables absentes).")


# ─────────────────────────────────────────────
# Création / nettoyage
# ─────────────────────────────────────────────

def creer_sauvegarde(dossier="manuel"):
    if dossier not in DOSSIERS:
        raise ValueError(f"Dossier de sauvegarde inconnu : {dossier}")
    try:
        from core.models import ParametresEntreprise
        ParametresEntreprise.synchroniser_logo()
    except Exception:
        pass  # la sauvegarde ne doit jamais échouer à cause du logo
    dest_dir = _racine() / dossier
    dest_dir.mkdir(parents=True, exist_ok=True)
    fichier = dest_dir / f"kis_planner_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.sqlite3"
    _copier_sqlite(_chemin_db(), fichier)
    return str(fichier)


def creer_sauvegarde_auto():
    """Une sauvegarde automatique par jour au plus."""
    dest_dir = _racine() / "auto"
    dest_dir.mkdir(parents=True, exist_ok=True)
    aujourd_hui = datetime.now().strftime("%Y%m%d")
    if list(dest_dir.glob(f"kis_planner_{aujourd_hui}_*.sqlite3")):
        return None
    return creer_sauvegarde("auto")


def nettoyer_anciennes_sauvegardes():
    """Applique la rétention dossier par dossier (une sauvegarde manuelle n'est jamais
    supprimée pour faire de la place aux automatiques)."""
    for dossier, garder in RETENTION.items():
        d = _racine() / dossier
        if not d.is_dir():
            continue
        fichiers = sorted(d.glob("*.sqlite3"), key=lambda f: f.stat().st_mtime, reverse=True)
        for f in fichiers[garder:]:
            f.unlink()


def lister_sauvegardes(dossier):
    d = _racine() / dossier
    resultat = []
    if not d.is_dir():
        return resultat
    for f in sorted(d.glob("*.sqlite3"), key=lambda p: p.stat().st_mtime, reverse=True):
        st = f.stat()
        resultat.append({
            "nom": f.name,
            "taille": round(st.st_size / 1024 / 1024, 2),
            "date": datetime.fromtimestamp(st.st_mtime).strftime("%d/%m/%Y %H:%M"),
            # Identifiant relatif (jamais un chemin absolu) : dossier/nom
            "chemin": f"{dossier}/{f.name}",
        })
    return resultat


# ─────────────────────────────────────────────
# Résolution sécurisée d'un nom reçu du navigateur
# ─────────────────────────────────────────────

def resoudre_sauvegarde(valeur):
    """Transforme 'manuel/xxx.sqlite3' (ou un ancien chemin complet) en fichier réel,
    uniquement s'il se trouve dans backups/<dossier connu>/."""
    if not valeur:
        raise SauvegardeInvalide("Aucune sauvegarde indiquée.")
    brut = str(valeur).replace("\\", "/")
    if ".." in PurePosixPath(brut).parts:
        raise SauvegardeInvalide("Chemin refusé.")
    p = PurePosixPath(brut)
    nom = p.name
    if not _NOM_VALIDE.match(nom):
        raise SauvegardeInvalide("Nom de sauvegarde invalide.")
    indice = p.parent.name
    ordre = ([indice] if indice in DOSSIERS else []) + [d for d in DOSSIERS if d != indice]
    racine = _racine().resolve()
    for dossier in ordre:
        candidat = (racine / dossier / nom).resolve()
        if candidat.parent == (racine / dossier).resolve() and candidat.is_file():
            return candidat
    raise SauvegardeInvalide("Sauvegarde introuvable.")


# ─────────────────────────────────────────────
# Restauration
# ─────────────────────────────────────────────

def restaurer_sauvegarde(fichier_backup, dossier_securite="securite_avant_restauration"):
    """Valide le fichier, garde une copie de sécurité de la base actuelle, puis copie
    le contenu *dans* la base en place (pas de remplacement de fichier : les connexions
    des autres threads Django voient simplement les nouvelles données)."""
    fichier_backup = Path(fichier_backup)
    valider_fichier_sqlite(fichier_backup)

    live = _chemin_db()
    if live.is_file() and live.stat().st_size > 0:
        creer_sauvegarde(dossier_securite)

    connections.close_all()
    src = sqlite3.connect(f"{fichier_backup.resolve().as_uri()}?mode=ro", uri=True)
    dst = sqlite3.connect(str(live))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return True
