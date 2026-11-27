"""
KIS Planner - Démarrage du serveur Django sur Android (via Chaquopy).

Appelé depuis MainActivity.kt :

    module.callAttr("start", filesDir.absolutePath, androidId, port, jeton)

Django écrit ses données (SQLite, médias, sauvegardes) dans le dossier privé de l'app,
applique les migrations seulement si nécessaire, crée l'utilisateur unique au premier
lancement, puis sert l'application sur 127.0.0.1:<port>. Le port est choisi au hasard par
Kotlin et un jeton secret protège le serveur des autres applications du téléphone
(voir core.middleware.LocalTokenMiddleware).
"""

import os
import sys
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DEFAULT_USERNAME = "kis"


def _preparer_django(data_dir, android_id, port, token):
    if BASE_DIR not in sys.path:
        sys.path.insert(0, BASE_DIR)

    os.environ["KIS_DATA_DIR"] = data_dir
    os.environ["KIS_ANDROID_ID"] = android_id
    os.environ["KIS_PORT"] = str(port)
    os.environ["KIS_LOCAL_TOKEN"] = token or ""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "techplanner.settings")
    os.environ.setdefault("DEBUG", "False")

    import django
    django.setup()


def _initialiser_donnees():
    from django.core.management import call_command
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    # `migrate` est coûteux : on ne le lance que s'il reste des migrations à appliquer.
    executeur = MigrationExecutor(connection)
    if executeur.migration_plan(executeur.loader.graph.leaf_nodes()):
        call_command("migrate", interactive=False, verbosity=0)

    from django.contrib.auth import get_user_model
    from django.utils.crypto import get_random_string
    User = get_user_model()
    if not User.objects.filter(username=DEFAULT_USERNAME).exists():
        # Mot de passe aléatoire et jamais affiché : la connexion se fait automatiquement
        # (AutoLoginMiddleware) pour les requêtes qui portent le jeton de l'application.
        User.objects.create_superuser(
            username=DEFAULT_USERNAME,
            email="kis@local",
            password=get_random_string(48),
        )


def _lancer_serveur(port):
    from django.core.management import call_command
    call_command(
        "runserver",
        f"127.0.0.1:{port}",
        use_reloader=False,
        use_threading=True,
    )


def start(data_dir, android_id, port=8000, token=""):
    """Point d'entrée appelé depuis Kotlin. Démarre le serveur dans un thread."""
    _preparer_django(data_dir, android_id, port, token)
    _initialiser_donnees()

    thread = threading.Thread(target=_lancer_serveur, args=(port,), daemon=True)
    thread.start()
    return "OK"
