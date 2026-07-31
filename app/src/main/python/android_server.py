"""
KIS Planner - Démarrage du serveur Django sur Android (via Chaquopy).

Ce module est appelé depuis MainActivity.kt :

    val py = Python.getInstance()
    val module = py.getModule("android_server")
    module.callAttr("start", filesDir.absolutePath)

Il configure Django pour écrire ses données (SQLite, médias, sauvegardes)
dans le dossier privé de l'app Android, applique les migrations, crée
l'utilisateur unique au premier lancement, puis démarre le serveur de
développement Django sur 127.0.0.1:8000.
"""

import os
import sys
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DEFAULT_USERNAME = "kis"
DEFAULT_PASSWORD = "kis-planner-2026"  # usage local uniquement, non exposé


def _preparer_django(data_dir, android_id):
    if BASE_DIR not in sys.path:
        sys.path.insert(0, BASE_DIR)

    os.environ["KIS_DATA_DIR"] = data_dir
    os.environ["KIS_ANDROID_ID"] = android_id
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "techplanner.settings")
    os.environ.setdefault("DEBUG", "True")

    import django
    django.setup()


def _initialiser_donnees():
    from django.core.management import call_command

    call_command("migrate", interactive=False, verbosity=0)

    from django.contrib.auth import get_user_model
    User = get_user_model()
    if not User.objects.filter(username=DEFAULT_USERNAME).exists():
        User.objects.create_superuser(
            username=DEFAULT_USERNAME,
            email="kis@local",
            password=DEFAULT_PASSWORD,
        )


def _lancer_serveur():
    from django.core.management import call_command
    call_command(
        "runserver",
        "127.0.0.1:8000",
        use_reloader=False,
        use_threading=True,
    )


def start(data_dir, android_id):
    """Point d'entrée appelé depuis Kotlin. Démarre le serveur dans un thread."""
    _preparer_django(data_dir, android_id)
    _initialiser_donnees()

    thread = threading.Thread(target=_lancer_serveur, daemon=True)
    thread.start()
    return "OK"
