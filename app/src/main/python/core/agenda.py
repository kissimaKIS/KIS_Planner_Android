"""TechPlanner - Agenda : détection des conflits d'horaire d'un technicien."""

from datetime import timedelta

from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import RendezVous

DUREE_PAR_DEFAUT = timedelta(hours=1)


def lire_datetime(texte):
    """'2026-12-01T09:30' (champ datetime-local) -> datetime aware, ou None si vide/invalide."""
    dt = parse_datetime((texte or '').strip()) if texte else None
    if dt is not None and timezone.is_naive(dt):
        dt = timezone.make_aware(dt)
    return dt


def conflits(technicien, debut, fin=None, exclure_pk=None):
    """Rendez-vous actifs du technicien qui chevauchent [debut, fin). Sans fin : une heure."""
    fin = fin or debut + DUREE_PAR_DEFAUT
    candidats = RendezVous.objects.filter(
        technicien=technicien, statut__in=RendezVous.STATUTS_ACTIFS,
        date_debut__lt=fin, date_debut__gte=debut - timedelta(days=1),
    ).select_related('client')
    if exclure_pk:
        candidats = candidats.exclude(pk=exclure_pk)
    # fin d'un RDV existant sans date de fin = début + durée par défaut
    return [r for r in candidats if (r.date_fin or r.date_debut + DUREE_PAR_DEFAUT) > debut]
