"""Signaux : toute modification qui change un rappel relance le calcul des alarmes Android."""

from django.db import transaction
from django.db.models.signals import post_delete, post_save

from . import android_bridge
from .models import Client, ParametresEntreprise, RendezVous


def _resynchroniser(**kwargs):
    # Après validation de la transaction : Kotlin relit la base et doit voir les nouvelles données.
    # On cherche la fonction au moment de l'appel (et non à l'import) pour rester testable.
    transaction.on_commit(lambda: android_bridge.resynchroniser_rappels())


for _modele in (RendezVous, ParametresEntreprise, Client):
    post_save.connect(_resynchroniser, sender=_modele, dispatch_uid=f"resync_save_{_modele.__name__}")
post_delete.connect(_resynchroniser, sender=RendezVous, dispatch_uid="resync_delete_RendezVous")
