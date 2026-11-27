"""
Pont Python -> Android (Chaquopy).

Quand les données qui alimentent les rappels changent (rendez-vous, réglages, clients), on
demande à Kotlin de recalculer les alarmes. Hors Android (PC, tests), le module `java`
n'existe pas : l'appel est simplement ignoré.
"""

import logging

logger = logging.getLogger(__name__)


def resynchroniser_rappels():
    """Retourne True si Kotlin a bien été sollicité."""
    try:
        from java import jclass  # fourni par Chaquopy uniquement
    except ImportError:
        return False
    try:
        contexte = jclass("com.chaquo.python.Python").getPlatform().getApplication()
        jclass("com.kisplanner.app.RappelScheduler").planifier(contexte)
        return True
    except Exception:
        logger.exception("Resynchronisation des rappels impossible")
        return False
