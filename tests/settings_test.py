"""Réglages Django pour les tests : base SQLite en mémoire, dossier de données jetable.

Les tests vivent hors de app/src/main/python : ils ne partent pas dans l'APK.
"""
import os
import tempfile

os.environ.setdefault("KIS_DATA_DIR", tempfile.mkdtemp(prefix="kis_tests_"))
os.environ.setdefault("KIS_ANDROID_ID", "test-android-id")
os.environ.pop("KIS_LOCAL_TOKEN", None)

from techplanner.settings import *  # noqa: E402,F401,F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
