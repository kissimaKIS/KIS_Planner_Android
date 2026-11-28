"""
TechPlanner - Settings
Application de planification pour techniciens/designers
"""

from pathlib import Path
from decouple import config
from django.contrib.messages import constants as messages

BASE_DIR = Path(__file__).resolve().parent.parent

# ─────────────────────────────────────────────
# SÉCURITÉ
# ─────────────────────────────────────────────

# Dossier de données (fourni par l'app Android via KIS_DATA_DIR ; sinon BASE_DIR sur PC)
DATA_DIR = Path(config('KIS_DATA_DIR', default=str(BASE_DIR)))
DATA_DIR.mkdir(parents=True, exist_ok=True)


def _cle_secrete():
    """Clé secrète propre à chaque installation (jamais une valeur publique en dur).

    Priorité à la variable SECRET_KEY ; sinon une clé aléatoire est générée au premier
    lancement et conservée dans le dossier de données (les sessions survivent ainsi
    aux redémarrages)."""
    depuis_env = config('SECRET_KEY', default='')
    if depuis_env:
        return depuis_env
    import secrets
    fichier = DATA_DIR / 'secret.key'
    try:
        if fichier.exists():
            valeur = fichier.read_text(encoding='utf-8').strip()
            if valeur:
                return valeur
        valeur = secrets.token_urlsafe(64)
        fichier.write_text(valeur, encoding='utf-8')
        return valeur
    except OSError:
        return secrets.token_urlsafe(64)


SECRET_KEY = _cle_secrete()

# Jamais de mode debug par défaut : il afficherait du code et des variables en cas d'erreur.
DEBUG = config('DEBUG', default=False, cast=bool)

# Le serveur n'est joignable que depuis l'appareil lui-même.
ALLOWED_HOSTS = config('ALLOWED_HOSTS', default='127.0.0.1,localhost').split(',')

APP_VERSION = '1.1.1'   # version commerciale (affichée)
APP_BUILD = 3           # numéro de build = versionCode Android (build.gradle)

SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# ─────────────────────────────────────────────
# APPLICATIONS
# ─────────────────────────────────────────────

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # Application métier
    'core',
]

# ─────────────────────────────────────────────
# MIDDLEWARE
# ─────────────────────────────────────────────

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',

    'core.middleware.LocalTokenMiddleware',
    'core.middleware.LicenceMiddleware',

    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',

    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'core.middleware.AutoLoginMiddleware',
    'core.middleware.VerrouPinMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',

    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'techplanner.urls'

# ─────────────────────────────────────────────
# TEMPLATES
# ─────────────────────────────────────────────

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [
            BASE_DIR / 'templates'
        ],
        'APP_DIRS': True,
        'OPTIONS': {
            # Filtres disponibles dans tous les templates sans {% load %} : |montant, |libelle_statut
            'builtins': ['core.templatetags.core_extras'],
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',

                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',

                'core.context_processors.parametres_entreprise',
                'core.context_processors.utilisateur_infos',
                'core.context_processors.rappel_licence',
            ],
        },
    },
]

WSGI_APPLICATION = 'techplanner.wsgi.application'

# ─────────────────────────────────────────────
# BASE DE DONNÉES
# ─────────────────────────────────────────────
# Version Android : SQLite, stockée dans un dossier inscriptible
# fourni par l'app Android (KIS_DATA_DIR). En dehors d'Android
# (tests sur PC), on retombe simplement dans BASE_DIR.

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': DATA_DIR / 'kis_planner.sqlite3',
    }
}

# ─────────────────────────────────────────────
# VALIDATION DES MOTS DE PASSE
# ─────────────────────────────────────────────

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# ─────────────────────────────────────────────
# INTERNATIONALISATION
# ─────────────────────────────────────────────

LANGUAGE_CODE = 'fr-fr'

TIME_ZONE = 'Africa/Bamako'

USE_I18N = True

USE_TZ = True

# ─────────────────────────────────────────────
# FICHIERS STATIQUES
# ─────────────────────────────────────────────

STATIC_URL = '/static/'

STATIC_ROOT = BASE_DIR / 'staticfiles'

STATICFILES_DIRS = [
    BASE_DIR / 'static'
]

# Sert les fichiers de static/ directement (DEBUG est désactivé, donc pas de serveur de dev).
WHITENOISE_USE_FINDERS = True

STATICFILES_STORAGE = (
    'whitenoise.storage.StaticFilesStorage'
)

# ─────────────────────────────────────────────
# MÉDIAS
# ─────────────────────────────────────────────

MEDIA_URL = '/media/'

MEDIA_ROOT = DATA_DIR / 'media'

# ─────────────────────────────────────────────
# MODÈLES DJANGO
# ─────────────────────────────────────────────

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ─────────────────────────────────────────────
# AUTHENTIFICATION
# ─────────────────────────────────────────────

LOGIN_URL = '/connexion/'

LOGIN_REDIRECT_URL = '/dashboard/'

LOGOUT_REDIRECT_URL = '/connexion/'

# ─────────────────────────────────────────────
# MESSAGES FLASH
# ─────────────────────────────────────────────

MESSAGE_TAGS = {
    messages.DEBUG: 'debug',
    messages.INFO: 'info',
    messages.SUCCESS: 'success',
    messages.WARNING: 'warning',
    messages.ERROR: 'error',
}

# ─────────────────────────────────────────────
# CSRF
# ─────────────────────────────────────────────

# Le port est choisi au hasard à chaque démarrage : Django accepte l'origine de sa propre
# requête (Host = Origin) ; rien à lister ici.
CSRF_TRUSTED_ORIGINS = []
CSRF_COOKIE_SAMESITE = 'Strict'
SESSION_COOKIE_SAMESITE = 'Strict'

# ─────────────────────────────────────────────
# SESSION
# ─────────────────────────────────────────────

SESSION_COOKIE_AGE = 86400

SESSION_SAVE_EVERY_REQUEST = True

SESSION_EXPIRE_AT_BROWSER_CLOSE = True