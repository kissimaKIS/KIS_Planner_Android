"""
TechPlanner - Vues principales
Gestion des rôles : Gérant (superuser / groupe Gérants) vs Technicien
"""

from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User, Group
from django.contrib import messages
from django.http import FileResponse, HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_POST, require_http_methods
from django.db import transaction
from django.db.models import Q, Sum, Count
from django.db.models.functions import Coalesce
from django.core.exceptions import SuspiciousOperation, ValidationError
from django.http.multipartparser import MultiPartParserError
import re
from decimal import Decimal, InvalidOperation
from itertools import zip_longest
from datetime import date, datetime, timedelta
from pathlib import Path
from .models import (
    ParametresEntreprise, ProfilTechnicien,
    Client, RendezVous, DevisFacture, Livraison
)
from django.conf import settings
from .pdf_generator import generer_pdf_facture
from .decorators import gerant_required
from .forms import DocumentForm, lire_lignes
from .formats import arrondir, formater_montant
from . import services, agenda
from .models import _en_date as en_date
from .backup_utils import (
    SauvegardeInvalide,
    creer_sauvegarde,
    creer_sauvegarde_auto,
    lister_sauvegardes,
    nettoyer_anciennes_sauvegardes,
    resoudre_sauvegarde,
    restaurer_sauvegarde,
)


from .licence_utils import (
    get_display_id, get_machine_id, save_license, check_license,
    get_remaining_days, generate_signature, identite_connue, memoriser_identite, renouveler
)
from kis_license_client import best_key_version
from .licence_utils import PROFIL
import urllib.parse
import urllib.request
import urllib.error # Ajouté
import json
from django.middleware.csrf import get_token


# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────

def est_gerant(user):
    """Retourne True si l'utilisateur est Gérant (superuser ou groupe Gérants)."""
    return user.is_superuser or user.groups.filter(name='Gérants').exists()


def get_profil_technicien(user):
    """
    OBSOLÈTE : Les techniciens ne sont plus des comptes utilisateurs.
    Retourne toujours None.
    """
    return None


# ─────────────────────────────────────────────
# AUTHENTIFICATION
# ─────────────────────────────────────────────

def vue_connexion(request):
    """Page de connexion."""
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            try:
                creer_sauvegarde_auto()
                nettoyer_anciennes_sauvegardes()
            except Exception:
                pass
            next_url = request.GET.get('next', 'dashboard')
            return redirect(next_url)
        else:
            messages.error(request, "Identifiants incorrects. Vérifiez votre nom d'utilisateur et mot de passe.")

    return render(request, 'auth/connexion.html')


def vue_deconnexion(request):
    """Déconnexion."""
    logout(request)
    return redirect('connexion')


# ─────────────────────────────────────────────
# DASHBOARD
# ─────────────────────────────────────────────

def _indicateurs_encaissement():
    """Argent à recevoir et devis en attente de réponse, pour le tableau de bord du gérant."""
    services.maj_statuts_automatiques()
    dues = DevisFacture.objects.filter(type_document='facture', statut__in=DevisFacture.STATUTS_A_ENCAISSER)
    return {
        'a_encaisser_total': sum((f.solde_restant for f in dues), Decimal('0')),
        'factures_en_retard': dues.filter(statut='en_retard').count(),
        'devis_en_attente': DevisFacture.objects.filter(type_document='devis', statut='envoye').count(),
    }


@login_required
def vue_dashboard(request):
    """
    Dashboard principal :
    - Gérant : vue globale de tous les techniciens du jour
    - Technicien : uniquement ses RDV du jour
    """
    aujourd_hui = date.today()
    user = request.user
    context = {
        'aujourd_hui': aujourd_hui,
        'est_gerant': est_gerant(user),
    }

    if est_gerant(user):
        # Vue gérant : tous les RDV du jour, triés par heure
        rdv_aujourd_hui = RendezVous.objects.filter(
            date_debut__date=aujourd_hui
        ).select_related('technicien', 'client').order_by('date_debut')

        # Sauvegarde auto
        try:
            creer_sauvegarde_auto()
        except Exception:
            pass

        # Stats globales
        context.update({
            'rdv_aujourd_hui': rdv_aujourd_hui,
            'total_rdv': rdv_aujourd_hui.count(),
            'rdv_termines': rdv_aujourd_hui.filter(statut='termine').count(),
            'rdv_en_attente': rdv_aujourd_hui.filter(statut__in=RendezVous.STATUTS_ACTIFS).count(),
            **_indicateurs_encaissement(),
            'livraisons_a_preparer': Livraison.objects.filter(statut='a_preparer').count(),
            'livraisons_en_cours': Livraison.objects.filter(statut='en_cours').count(),
            'techniciens': ProfilTechnicien.objects.filter(actif=True),
        })
    else:
        # Vue technicien : seulement ses propres RDV du jour
        profil = get_profil_technicien(user)
        if not profil:
            messages.warning(request, "Votre profil technicien n'est pas configuré. Contactez le gérant.")
            return render(request, 'dashboard.html', context)

        rdv_aujourd_hui = RendezVous.objects.filter(
            technicien=profil,
            date_debut__date=aujourd_hui
        ).select_related('client').order_by('date_debut')

        mes_livraisons = Livraison.objects.filter(
            technicien=profil,
            statut__in=['a_preparer', 'en_cours']
        ).select_related('client', 'facture')

        context.update({
            'profil': profil,
            'rdv_aujourd_hui': rdv_aujourd_hui,
            'mes_livraisons': mes_livraisons,
        })

    return render(request, 'dashboard.html', context)


# ─────────────────────────────────────────────
# RENDEZ-VOUS
# ─────────────────────────────────────────────

@login_required
def vue_liste_rdv(request):
    """Liste des rendez-vous avec filtres."""
    user = request.user
    filtre_date = request.GET.get('date', '')
    filtre_statut = request.GET.get('statut', '')

    if est_gerant(user):
        rdv_qs = RendezVous.objects.all().select_related('technicien', 'client')
        techniciens = ProfilTechnicien.objects.filter(actif=True)
        filtre_tech = request.GET.get('technicien', '')
        if filtre_tech:
            rdv_qs = rdv_qs.filter(technicien__id=filtre_tech)
    else:
        profil = get_profil_technicien(user)
        if not profil:
            return redirect('dashboard')
        rdv_qs = RendezVous.objects.filter(technicien=profil).select_related('client')
        techniciens = None
        filtre_tech = ''

    if filtre_date:
        rdv_qs = rdv_qs.filter(date_debut__date=filtre_date)
    if filtre_statut == 'actifs':
        rdv_qs = rdv_qs.filter(statut__in=RendezVous.STATUTS_ACTIFS)
    elif filtre_statut:
        rdv_qs = rdv_qs.filter(statut=filtre_statut)

    rdv_qs = rdv_qs.order_by('-date_debut')

    context = {
        'rdv_liste': rdv_qs,
        'techniciens': techniciens,
        'statut_choices': RendezVous.STATUT_CHOICES,
        'filtre_date': filtre_date,
        'filtre_statut': filtre_statut,
        'est_gerant': est_gerant(user),
    }
    return render(request, 'rdv/liste.html', context)


@login_required
def vue_detail_rdv(request, rdv_id):
    """Détail d'un rendez-vous."""
    user = request.user
    if est_gerant(user):
        rdv = get_object_or_404(RendezVous, pk=rdv_id)
    else:
        profil = get_profil_technicien(user)
        rdv = get_object_or_404(RendezVous, pk=rdv_id, technicien=profil)

    lien_rappel = ''
    if est_gerant(user) and rdv.client.numero_whatsapp and rdv.statut in RendezVous.STATUTS_ACTIFS:
        lien_rappel = services.lien_whatsapp(
            rdv.client.numero_whatsapp,
            services.message_rappel_rdv(rdv, ParametresEntreprise.get_instance()))

    context = {
        'rdv': rdv,
        'est_gerant': est_gerant(user),
        'facture': rdv.facture_associee,
        'lien_rappel': lien_rappel,
    }
    return render(request, 'rdv/detail.html', context)


@login_required
@require_POST
def htmx_cloturer_rdv(request, rdv_id):
    """
    Vue HTMX : Clôture d'un rendez-vous.
    Retourne un fragment HTML avec le Toast de confirmation.
    """
    user = request.user
    if est_gerant(user):
        rdv = get_object_or_404(RendezVous, pk=rdv_id)
    else:
        profil = get_profil_technicien(user)
        rdv = get_object_or_404(RendezVous, pk=rdv_id, technicien=profil)

    if rdv.statut in RendezVous.STATUTS_ACTIFS:
        notes = request.POST.get('notes_technicien', '')
        rdv.statut = 'termine'
        rdv.termine_le = timezone.now()
        rdv.notes_technicien = notes
        rdv.save()
        messages.success(request, f"✅ RDV '{rdv.titre}' clôturé avec succès !")
    else:
        messages.warning(request, f"⚠️ Ce rendez-vous est déjà au statut : {rdv.get_statut_display()}")

    # Rendu partiel du RDV mis à jour + toast
    return render(request, 'partials/rdv_card.html', {
        'rdv': rdv,
        'est_gerant': est_gerant(user),
    })


class ConflitAgenda(Exception):
    """Le technicien a déjà un rendez-vous sur ce créneau (le gérant peut forcer)."""


@login_required
@gerant_required
def vue_creer_rdv(request):
    """Création d'un rendez-vous (Gérant uniquement)."""
    conflit = None
    if request.method == 'POST':
        try:
            tech_id = request.POST.get('technicien')
            client_id = request.POST.get('client')
            technicien = get_object_or_404(ProfilTechnicien, pk=tech_id)
            client = get_object_or_404(Client, pk=client_id)

            debut = agenda.lire_datetime(request.POST.get('date_debut'))
            if debut and not request.POST.get('forcer'):
                pris = agenda.conflits(technicien, debut, agenda.lire_datetime(request.POST.get('date_fin')))
                if pris:
                    raise ConflitAgenda(" ; ".join(
                        f"{r.titre} ({timezone.localtime(r.date_debut):%d/%m à %H:%M}, {r.client.nom_complet})"
                        for r in pris))

            rdv = RendezVous.objects.create(
                technicien=technicien,
                client=client,
                titre=request.POST.get('titre'),
                description=request.POST.get('description', ''),
                date_debut=request.POST.get('date_debut'),
                date_fin=request.POST.get('date_fin') or None,
                adresse_intervention=request.POST.get('adresse_intervention', ''),
                priorite=request.POST.get('priorite', 'normale'),
            )
            # Nettoyage session après création réussie
            request.session.pop('temp_rdv_data', None)

            messages.success(request, f"✅ Rendez-vous '{rdv.titre}' créé avec succès !")
            return redirect('detail_rdv', rdv_id=rdv.pk)
        except ConflitAgenda as e:
            conflit = str(e)
            temp_data_saisie = {k: request.POST.get(k, '') for k in (
                'titre', 'technicien', 'client', 'date_debut', 'date_fin',
                'adresse_intervention', 'priorite', 'description')}
            request.session['temp_rdv_data'] = temp_data_saisie
        except Exception as e:
            messages.error(request, f"❌ Erreur lors de la création : {str(e)}")

    techniciens = ProfilTechnicien.objects.filter(actif=True)
    clients = Client.objects.all().order_by('nom')

    # Récupération des données temporaires si elles existent
    temp_data = request.session.get('temp_rdv_data', {})

    context = {
        'techniciens': techniciens,
        'clients': clients,
        'priorite_choices': RendezVous.PRIORITE_CHOICES,
        'est_gerant': True,
        'temp_data': temp_data,
        'conflit': conflit,
    }
    return render(request, 'rdv/creer.html', context)


@login_required
@gerant_required
@require_POST
def htmx_sauvegarder_rdv_temp(request):
    """Sauvegarde les données du formulaire en session avant d'aller créer un client."""
    data = {
        'titre': request.POST.get('titre', ''),
        'technicien': request.POST.get('technicien', ''),
        'date_debut': request.POST.get('date_debut', ''),
        'date_fin': request.POST.get('date_fin', ''),
        'priorite': request.POST.get('priorite', 'normale'),
        'adresse_intervention': request.POST.get('adresse_intervention', ''),
        'description': request.POST.get('description', ''),
    }
    request.session['temp_rdv_data'] = data

    response = HttpResponse()
    response['HX-Redirect'] = redirect('creer_client').url + "?source=rdv"
    return response

@login_required
@gerant_required
def vue_modifier_rdv(request, rdv_id):
    conflit = None

    rdv = get_object_or_404(
        RendezVous,
        pk=rdv_id
    )

    if request.method == 'POST':
        try:

            ancien_technicien = rdv.technicien
            ancienne_date = rdv.date_debut

            tech_id = request.POST.get('technicien')
            client_id = request.POST.get('client')

            rdv.technicien = get_object_or_404(
                ProfilTechnicien,
                pk=tech_id
            )

            rdv.client = get_object_or_404(
                Client,
                pk=client_id
            )

            rdv.titre = request.POST.get('titre')
            rdv.description = request.POST.get(
                'description',
                ''
            )

            # Conversion des dates pour comparaison fiable
            nouvelle_date_debut_str = request.POST.get('date_debut')
            rdv.date_fin = request.POST.get('date_fin') or None
            rdv.adresse_intervention = request.POST.get('adresse_intervention', '')
            rdv.priorite = request.POST.get('priorite', 'normale')

            # On vérifie si la date ou l'heure a changé par rapport à l'original
            changement_date = timezone.localtime(ancienne_date).strftime('%Y-%m-%dT%H:%M') != nouvelle_date_debut_str

            if (ancien_technicien != rdv.technicien or changement_date):
                rdv.statut = "reporte"

            debut = agenda.lire_datetime(nouvelle_date_debut_str)
            fin = agenda.lire_datetime(request.POST.get('date_fin'))
            if debut:
                rdv.date_debut = debut
                rdv.date_fin = fin
                # On ne contrôle que si le créneau ou le technicien change (un RDV déjà en
                # chevauchement ne doit pas bloquer la simple correction d'une adresse).
                if not request.POST.get('forcer') and (changement_date or ancien_technicien != rdv.technicien):
                    pris = agenda.conflits(rdv.technicien, debut, fin, exclure_pk=rdv.pk)
                    if pris:
                        raise ConflitAgenda(" ; ".join(
                            f"{r.titre} ({timezone.localtime(r.date_debut):%d/%m à %H:%M}, {r.client.nom_complet})"
                            for r in pris))
            else:
                rdv.date_debut = nouvelle_date_debut_str
            rdv.save()

            messages.success(
                request,
                "✅ Rendez-vous modifié avec succès."
            )

            return redirect(
                'detail_rdv',
                rdv_id=rdv.pk
            )

        except ConflitAgenda as e:
            conflit = str(e)
        except Exception as e:

            messages.error(
                request,
                f"❌ {e}"
            )

    techniciens = ProfilTechnicien.objects.filter(
        actif=True
    )

    clients = Client.objects.all().order_by('nom')

    context = {
        'conflit': conflit,
        'rdv': rdv,
        'techniciens': techniciens,
        'clients': clients,
        'priorite_choices': RendezVous.PRIORITE_CHOICES,
        'est_gerant': True,
    }

    return render(
        request,
        'rdv/modifier.html',
        context
    )

@login_required
@gerant_required
@require_POST
def annuler_rdv(request, pk):

    rdv = get_object_or_404(
        RendezVous,
        pk=pk
    )

    rdv.statut = "annule"
    rdv.save()

    messages.success(
        request,
        "Rendez-vous annulé."
    )

    return redirect("liste_rdv")

# ─────────────────────────────────────────────
# CLIENTS (Gérant uniquement)
# ─────────────────────────────────────────────

@login_required
@gerant_required
def vue_liste_clients(request):
    """Liste des clients."""
    recherche = request.GET.get('q', '')
    clients = Client.objects.all()
    if recherche:
        clients = clients.filter(
            Q(nom__icontains=recherche) |
            Q(prenom__icontains=recherche) |
            Q(entreprise__icontains=recherche) |
            Q(telephone__icontains=recherche)
        )
    return render(request, 'clients/liste.html', {
        'clients': clients,
        'recherche': recherche,
        'est_gerant': True,
    })


@login_required
@gerant_required
def vue_creer_client(request):
    """Création d'un client."""
    doublon = None
    if request.method == 'POST':
        try:
            tel = (request.POST.get('telephone') or '').strip()
            doublon = None if request.POST.get('forcer') else (
                Client.objects.filter(telephone=tel).first() if tel else None)
            if doublon:
                raise ValueError("doublon")
            client = Client.objects.create(
                nom=request.POST.get('nom'),
                prenom=request.POST.get('prenom', ''),
                entreprise=request.POST.get('entreprise', ''),
                telephone=request.POST.get('telephone'),
                telephone_whatsapp=request.POST.get('telephone_whatsapp', ''),
                email=request.POST.get('email', ''),
                adresse=request.POST.get('adresse', ''),
                ville=request.POST.get('ville', ''),
                code_postal=request.POST.get('code_postal', ''),
                notes=request.POST.get('notes', ''),
            )
            messages.success(request, f"✅ Client '{client.nom_complet}' créé avec succès !")

            if request.GET.get('source') == 'rdv':
                return redirect('creer_rdv')

            return redirect('liste_clients')
        except ValueError:
            pass  # doublon : le formulaire est réaffiché avec l'avertissement
        except Exception as e:
            messages.error(request, f"❌ Erreur : {str(e)}")

    return render(request, 'clients/creer.html', {
        'est_gerant': True, 'doublon': doublon,
        'saisie': request.POST if request.method == 'POST' else {}})


@login_required
def vue_detail_client(request, client_id):
    """Fiche client : coordonnées, rendez-vous, documents et solde dû."""
    client = get_object_or_404(Client, pk=client_id)
    if est_gerant(request.user):
        rdvs = RendezVous.objects.filter(client=client)
        docs = DevisFacture.objects.filter(client=client)
    else:
        profil = get_profil_technicien(request.user)
        rdvs = RendezVous.objects.filter(client=client, technicien=profil)
        docs = DevisFacture.objects.filter(client=client, technicien=profil)
    services.maj_statuts_automatiques()
    a_encaisser = docs.filter(type_document='facture', statut__in=DevisFacture.STATUTS_A_ENCAISSER)
    return render(request, 'clients/detail.html', {
        'client': client,
        'rdvs': rdvs.select_related('technicien').order_by('-date_debut')[:20],
        'documents': docs.select_related('technicien').order_by('-date_emission', '-id')[:20],
        'solde_du': sum((f.solde_restant for f in a_encaisser), Decimal('0')),
        'est_gerant': est_gerant(request.user),
    })


@login_required
@gerant_required
def vue_modifier_client(request, client_id):
    """Modification d'un client."""
    client = get_object_or_404(Client, pk=client_id)
    if request.method == 'POST':
        try:
            client.nom = request.POST.get('nom')
            client.prenom = request.POST.get('prenom', '')
            client.entreprise = request.POST.get('entreprise', '')
            client.telephone = request.POST.get('telephone')
            client.telephone_whatsapp = request.POST.get('telephone_whatsapp', '')
            client.email = request.POST.get('email', '')
            client.adresse = request.POST.get('adresse', '')
            client.ville = request.POST.get('ville', '')
            client.code_postal = request.POST.get('code_postal', '')
            client.notes = request.POST.get('notes', '')
            client.save()
            messages.success(request, f"✅ Client mis à jour.")
            return redirect('liste_clients')
        except Exception as e:
            messages.error(request, f"❌ Erreur : {str(e)}")

    return render(request, 'clients/modifier.html', {'client': client, 'est_gerant': True})


# ─────────────────────────────────────────────
# FACTURATION
# ─────────────────────────────────────────────

def _documents_visibles(request):
    """Gérant : tous les documents ; technicien : les siens uniquement."""
    if est_gerant(request.user):
        return DevisFacture.objects.all()
    profil = get_profil_technicien(request.user)
    return DevisFacture.objects.filter(technicien=profil) if profil else DevisFacture.objects.none()


def _document_ou_404(request, facture_id):
    return get_object_or_404(_documents_visibles(request), pk=facture_id)


@login_required
def vue_liste_factures(request):
    """Liste des devis/factures, avec filtres et recherche."""
    services.maj_statuts_automatiques()
    filtre_type = request.GET.get('type', '')
    filtre_statut = request.GET.get('statut', '')
    recherche = request.GET.get('q', '').strip()

    factures_qs = _documents_visibles(request).select_related('client', 'technicien')
    if filtre_type:
        factures_qs = factures_qs.filter(type_document=filtre_type)
    if filtre_statut == 'a_encaisser':
        factures_qs = factures_qs.filter(type_document='facture', statut__in=DevisFacture.STATUTS_A_ENCAISSER)
    elif filtre_statut:
        factures_qs = factures_qs.filter(statut=filtre_statut)
    if recherche:
        factures_qs = factures_qs.filter(
            Q(numero__icontains=recherche) | Q(client__nom__icontains=recherche)
            | Q(client__prenom__icontains=recherche) | Q(client__entreprise__icontains=recherche)
        )

    context = {
        'factures': factures_qs.order_by('-date_emission', '-id'),
        'filtre_type': filtre_type,
        'filtre_statut': filtre_statut,
        'recherche': recherche,
        'est_gerant': est_gerant(request.user),
    }
    return render(request, 'facturation/liste.html', context)


# ── Formulaire de devis/facture (création et modification) ───────────────

CLES_FORMULAIRE = [
    'type_document', 'statut', 'client', 'technicien', 'taux_tva_applique', 'remise_pourcent',
    'date_emission', 'date_echeance', 'date_validite', 'notes', 'description_travaux',
    'moyen_paiement', 'date_paiement',
]


def _nombre(valeur):
    """Decimal -> texte sans zéros inutiles (1500.00 -> '1500')."""
    return format(Decimal(valeur).normalize(), 'f')


def _valeurs_formulaire(post=None, doc=None, params=None, rdv=None):
    """Valeurs affichées par le formulaire : ce que l'utilisateur vient de saisir (en cas d'erreur),
    le document modifié, ou les valeurs par défaut."""
    if post is not None:
        valeurs = {k: post.get(k, '') for k in CLES_FORMULAIRE}
        lignes = [
            {'designation': d, 'quantite': q, 'prix': p}
            for d, q, p in zip_longest(
                post.getlist('ligne_designation'), post.getlist('ligne_quantite'),
                post.getlist('ligne_prix'), fillvalue='')
        ]
    elif doc is not None:
        valeurs = {
            'type_document': doc.type_document, 'statut': doc.statut,
            'client': doc.client_id, 'technicien': doc.technicien_id,
            'taux_tva_applique': _nombre(doc.taux_tva_applique),
            'remise_pourcent': _nombre(doc.remise_pourcent),
            'date_emission': doc.date_emission.isoformat() if doc.date_emission else '',
            'date_echeance': doc.date_echeance.isoformat() if doc.date_echeance else '',
            'date_validite': doc.date_validite.isoformat() if doc.date_validite else '',
            'notes': doc.notes, 'description_travaux': doc.description_travaux,
            'moyen_paiement': '', 'date_paiement': '',
        }
        lignes = [
            {'designation': l.designation, 'quantite': _nombre(l.quantite), 'prix': _nombre(l.prix_unitaire)}
            for l in doc.lignes.all()
        ]
    else:
        valeurs = {k: '' for k in CLES_FORMULAIRE}
        valeurs.update({
            'type_document': 'facture', 'statut': 'emise',
            'client': rdv.client_id if rdv else '', 'technicien': rdv.technicien_id if rdv else '',
            'taux_tva_applique': _nombre(params.taux_tva), 'remise_pourcent': '0',
            'date_emission': timezone.localdate().isoformat(),
        })
        lignes = [{'designation': rdv.titre if rdv else '', 'quantite': '1', 'prix': ''}]
    valeurs['client'] = str(valeurs['client'])
    valeurs['technicien'] = str(valeurs['technicien'])
    return valeurs, (lignes or [{'designation': '', 'quantite': '1', 'prix': ''}])


def _signaler_erreurs(request, form, erreurs_lignes):
    for champ, erreurs in form.errors.items():
        etiquette = form.fields[champ].label if champ in form.fields else champ
        for erreur in erreurs:
            messages.error(request, f"❌ {etiquette} : {erreur}")
    for erreur in erreurs_lignes:
        messages.error(request, f"❌ {erreur}")


def _statut_initial(type_doc, demande):
    if type_doc == 'avoir':
        return 'brouillon'          # l'émission d'un avoir se fait à part (contrôles sur la facture d'origine)
    if type_doc == 'devis':
        return demande if demande in ('brouillon', 'envoye') else 'brouillon'
    return demande if demande in ('brouillon', 'emise', 'payee') else 'emise'


def _contexte_formulaire(request, params, valeurs, lignes, mode, rdv=None, doc=None):
    return {
        'params': params, 'valeurs': valeurs, 'lignes': lignes, 'mode': mode,
        'rdv': rdv, 'doc': doc,
        'clients': Client.objects.all().order_by('nom'),
        'techniciens': ProfilTechnicien.objects.filter(actif=True),
        'moyen_paiement_choices': DevisFacture.MOYEN_PAIEMENT,
        'est_gerant': est_gerant(request.user),
    }


@login_required
def vue_creer_facture(request, rdv_id=None):
    """Création d'un devis ou d'une facture, optionnellement liée à un RDV."""
    params = ParametresEntreprise.get_instance()
    profil = None if est_gerant(request.user) else get_profil_technicien(request.user)
    if not est_gerant(request.user) and not profil:
        return redirect('dashboard')
    rdv_qs = RendezVous.objects.all() if profil is None else RendezVous.objects.filter(technicien=profil)
    rdv = get_object_or_404(rdv_qs, pk=rdv_id) if rdv_id else None

    if request.method == 'POST':
        donnees = request.POST.copy()
        if profil:  # un technicien ne facture qu'en son nom
            donnees['technicien'] = str(profil.pk)
        form = DocumentForm(donnees)
        lignes_lues, erreurs_lignes = lire_lignes(request.POST)
        if form.is_valid() and not erreurs_lignes:
            type_doc = form.cleaned_data['type_document']
            demande = request.POST.get('statut', '')
            paiement_immediat = type_doc == 'facture' and demande == 'payee'
            try:
                with transaction.atomic():
                    doc = form.save(commit=False)
                    doc.rendez_vous = rdv
                    doc.montant_ht = Decimal('0')
                    # « Payée » à la création = émise + paiement du total (traçabilité des encaissements)
                    doc.statut = 'emise' if paiement_immediat else _statut_initial(type_doc, demande)
                    doc.save()
                    services.remplacer_lignes(doc, lignes_lues)
                    if paiement_immediat and doc.montant_ttc > 0:
                        services.enregistrer_paiement(
                            doc, doc.montant_ttc, en_date(request.POST.get('date_paiement', '')),
                            request.POST.get('moyen_paiement', ''))
                messages.success(request, f"✅ {doc.get_type_document_display()} {doc.numero} créé avec succès !")
                return redirect('detail_facture', facture_id=doc.pk)
            except ValidationError as e:
                messages.error(request, "❌ " + " ".join(e.messages))
        else:
            _signaler_erreurs(request, form, erreurs_lignes)
        valeurs, lignes = _valeurs_formulaire(post=donnees)
    else:
        valeurs, lignes = _valeurs_formulaire(params=params, rdv=rdv)

    return render(request, 'facturation/creer.html', _contexte_formulaire(request, params, valeurs, lignes, 'creation', rdv=rdv))


@login_required
def vue_modifier_document(request, facture_id):
    """Modification d'un brouillon. Un document émis ne se modifie pas : on le duplique."""
    doc = _document_ou_404(request, facture_id)
    if not doc.est_modifiable:
        messages.error(request, "❌ Un document émis ne peut plus être modifié. Dupliquez-le pour le corriger.")
        return redirect('detail_facture', facture_id=doc.pk)
    params = ParametresEntreprise.get_instance()

    if request.method == 'POST':
        post = request.POST.copy()
        post['type_document'] = doc.type_document  # le type ne change pas
        post['technicien'] = str(doc.technicien_id)
        form = DocumentForm(post, instance=doc)
        lignes_lues, erreurs_lignes = lire_lignes(post)
        if form.is_valid() and not erreurs_lignes:
            try:
                with transaction.atomic():
                    doc = form.save(commit=False)
                    doc.statut = _statut_initial(doc.type_document, post.get('statut', ''))
                    doc.save()
                    services.remplacer_lignes(doc, lignes_lues)
                messages.success(request, f"✅ {doc.numero} mis à jour.")
                return redirect('detail_facture', facture_id=doc.pk)
            except ValidationError as e:
                messages.error(request, "❌ " + " ".join(e.messages))
        else:
            _signaler_erreurs(request, form, erreurs_lignes)
        valeurs, lignes = _valeurs_formulaire(post=post)
        doc.refresh_from_db()
    else:
        valeurs, lignes = _valeurs_formulaire(doc=doc)

    return render(request, 'facturation/creer.html', _contexte_formulaire(request, params, valeurs, lignes, 'edition', doc=doc))


@login_required
@require_POST
def vue_creer_avoir(request, facture_id):
    """Crée un avoir (brouillon) sur une facture émise ou payée."""
    facture = _document_ou_404(request, facture_id)
    try:
        avoir = services.creer_avoir(facture)
    except ValidationError as e:
        messages.error(request, "❌ " + " ".join(e.messages))
        return redirect('detail_facture', facture_id=facture.pk)
    messages.success(request, f"✅ Avoir {avoir.numero} créé en brouillon : retirez les lignes à ne pas créditer, puis émettez-le.")
    return redirect('modifier_facture', facture_id=avoir.pk)


@login_required
def vue_detail_facture(request, facture_id):
    """Détail d'un devis/facture : lignes, totaux, paiements, actions."""
    services.maj_statuts_automatiques()
    params = ParametresEntreprise.get_instance()
    facture = get_object_or_404(
        _documents_visibles(request).select_related('client', 'technicien', 'rendez_vous', 'document_origine'),
        pk=facture_id,
    )
    # Lien de téléchargement du PDF avec le numéro du client : dans l'application, ce téléchargement
    # ouvre directement WhatsApp avec le PDF joint (voir MainActivity.telechargerEtPartager).
    lien = reverse('telecharger_pdf', args=[facture.pk])
    if facture.client.numero_whatsapp:
        lien += '?' + urllib.parse.urlencode({
            'wa': facture.client.numero_whatsapp,
            'txt': services.message_document(facture, params, pdf_joint=True)})

    context = {
        'facture': facture, 'params': params,
        'lignes': facture.lignes.all(), 'paiements': facture.paiements.all(),
        'lien_whatsapp': lien,
        'moyen_paiement_choices': DevisFacture.MOYEN_PAIEMENT,
        'aujourd_hui': timezone.localdate().isoformat(),
        'est_gerant': est_gerant(request.user),
    }
    return render(request, 'facturation/detail.html', context)


TRANSITIONS = {
    'facture': {
        'brouillon': {'emise', 'annulee'},
        'emise': {'payee', 'annulee'},
        'partielle': {'payee'},
        'en_retard': {'payee', 'annulee'},
    },
    'avoir': {
        'brouillon': {'emise', 'annulee'},
    },
    'devis': {
        'brouillon': {'envoye', 'refuse'},
        'envoye': {'accepte', 'refuse'},
        'expire': {'envoye'},
        'refuse': {'brouillon'},
    },
}


@login_required
@require_POST
def htmx_changer_statut_facture(request, facture_id):
    """Vue HTMX : changer le statut d'un devis/facture (transitions autorisées uniquement)."""
    facture = _document_ou_404(request, facture_id)
    nouveau = request.POST.get('statut')
    permises = TRANSITIONS.get(facture.type_document, {}).get(facture.statut, set())

    if nouveau not in permises:
        messages.error(request, "❌ Transition de statut non autorisée.")
    elif nouveau == 'annulee' and facture.total_paye > 0:
        messages.error(request, "❌ Des paiements sont enregistrés : une facture partiellement payée ne s'annule pas.")
    else:
        try:
            if facture.type_document == 'avoir' and nouveau == 'emise':
                services.emettre_avoir(facture)
            elif nouveau == 'payee':
                # « Marquer payée » = encaisser le reste à payer (garde la trace du paiement)
                services.enregistrer_paiement(
                    facture, facture.solde_restant, timezone.localdate(), request.POST.get('moyen', ''))
            else:
                facture.statut = nouveau
                facture.save()
            facture.refresh_from_db()
            messages.success(request, f"✅ Statut mis à jour : {facture.get_statut_display()}")
        except ValidationError as e:
            messages.error(request, "❌ " + " ".join(e.messages))

    return render(request, 'partials/facture_statut.html', {'facture': facture, 'est_gerant': est_gerant(request.user)})


@login_required
@require_POST
def vue_enregistrer_paiement(request, facture_id):
    """Enregistre un acompte ou le solde d'une facture."""
    facture = _document_ou_404(request, facture_id)
    try:
        brut = request.POST.get('montant', '').replace(' ', '').replace(' ', '').replace(',', '.')
        services.enregistrer_paiement(
            facture, Decimal(brut), en_date(request.POST.get('date', '')),
            request.POST.get('moyen', ''), request.POST.get('note', '')[:200])
        messages.success(request, "✅ Paiement enregistré.")
    except (InvalidOperation, ValueError):
        messages.error(request, "❌ Montant invalide.")
    except ValidationError as e:
        messages.error(request, "❌ " + " ".join(e.messages))
    return redirect('detail_facture', facture_id=facture.pk)


@login_required
@require_POST
def vue_convertir_devis(request, facture_id):
    """Transforme un devis accepté en facture (brouillon à relire)."""
    devis = _document_ou_404(request, facture_id)
    try:
        facture, creee = services.convertir_devis_en_facture(devis)
        messages.success(
            request,
            f"✅ Facture {facture.numero} créée à partir du devis {devis.numero}. Relisez-la puis émettez-la."
            if creee else f"Ce devis a déjà été converti : facture {facture.numero}.")
        return redirect('detail_facture', facture_id=facture.pk)
    except ValidationError as e:
        messages.error(request, "❌ " + " ".join(e.messages))
        return redirect('detail_facture', facture_id=devis.pk)


@login_required
@require_POST
def vue_dupliquer_document(request, facture_id):
    """Copie un document en brouillon (pour corriger une erreur ou rééditer un devis)."""
    doc = _document_ou_404(request, facture_id)
    copie = services.dupliquer_document(doc)
    messages.success(request, f"✅ Brouillon {copie.numero} créé. Corrigez-le puis émettez-le.")
    return redirect('modifier_facture', facture_id=copie.pk)


@login_required
def vue_telecharger_pdf(request, facture_id):
    """Génère et retourne le PDF du devis/facture via ReportLab."""
    facture = _document_ou_404(request, facture_id)
    params = ParametresEntreprise.get_instance()
    buffer = generer_pdf_facture(facture, params)

    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    nom_fichier = f"{facture.type_document}_{facture.numero}.pdf"
    response['Content-Disposition'] = f'attachment; filename="{nom_fichier}"'
    return response


# ─────────────────────────────────────────────
# LIVRAISONS
# ─────────────────────────────────────────────

@login_required
def vue_liste_livraisons(request):
    """Liste des livraisons avec filtrage par rôle."""
    user = request.user
    filtre_statut = request.GET.get('statut', '')

    if est_gerant(user):
        livraisons_qs = Livraison.objects.all().select_related(
            'client', 'technicien', 'facture'
        )
    else:
        profil = get_profil_technicien(user)
        if not profil:
            return redirect('dashboard')
        livraisons_qs = Livraison.objects.filter(technicien=profil).select_related(
            'client', 'facture'
        )

    if filtre_statut:
        livraisons_qs = livraisons_qs.filter(statut=filtre_statut)

    context = {
        'livraisons': livraisons_qs,
        'statut_choices': Livraison.STATUT_CHOICES,
        'filtre_statut': filtre_statut,
        'est_gerant': est_gerant(user),
    }
    return render(request, 'livraisons/liste.html', context)


@login_required
@require_POST
def htmx_changer_statut_livraison(request, livraison_id):
    """Vue HTMX : mise à jour du statut d'une livraison."""
    user = request.user
    if est_gerant(user):
        livraison = get_object_or_404(Livraison, pk=livraison_id)
    else:
        profil = get_profil_technicien(user)
        livraison = get_object_or_404(Livraison, pk=livraison_id, technicien=profil)

    nouveau_statut = request.POST.get('statut')
    if nouveau_statut in dict(Livraison.STATUT_CHOICES):
        livraison.statut = nouveau_statut
        if nouveau_statut == 'livre':
            livraison.date_livraison_effective = date.today()
        livraison.save()
        messages.success(request, f"✅ Livraison mise à jour : {livraison.get_statut_display()}")
    else:
        messages.error(request, "❌ Statut invalide.")

    return render(request, 'partials/livraison_card.html', {
        'livraison': livraison,
        'est_gerant': est_gerant(user),
    })


# ─────────────────────────────────────────────
# PARAMÈTRES (Gérant uniquement)
# ─────────────────────────────────────────────

def _entier_borne(brut, defaut, minimum, maximum):
    """Entier compris entre minimum et maximum ; sinon la valeur actuelle est conservée."""
    try:
        valeur = int(str(brut).strip())
    except (TypeError, ValueError):
        return defaut
    return valeur if minimum <= valeur <= maximum else defaut


def _heure_ou_vide(brut):
    """'HH:MM' valide, sinon chaîne vide (= fonction désactivée)."""
    import re
    brut = (brut or '').strip()
    return brut if re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', brut) else ''


@login_required
@gerant_required
def vue_parametres(request):
    """Page de configuration de l'entreprise."""
    params = ParametresEntreprise.get_instance()

    if request.method == 'POST':
        try:
            params.nom_entreprise = request.POST.get('nom_entreprise', params.nom_entreprise)
            params.activite = request.POST.get('activite', '')
            params.responsable = request.POST.get('responsable', '')
            params.adresse = request.POST.get('adresse', '')
            params.telephone = request.POST.get('telephone', '')
            params.email = request.POST.get('email', '')
            params.site_web = request.POST.get('site_web', '')
            params.siret = request.POST.get('siret', '')
            params.devise = request.POST.get('devise', params.devise)
            params.symbole_devise = request.POST.get('symbole_devise', params.symbole_devise)
            params.mentions_legales = request.POST.get('mentions_legales', '')
            params.modele_rappel_client = request.POST.get('modele_rappel_client', '').strip()

            # Montants et documents
            params.decimales = _entier_borne(request.POST.get('decimales'), params.decimales, 0, 4)
            params.validite_devis_jours = _entier_borne(
                request.POST.get('validite_devis_jours'), params.validite_devis_jours, 1, 365)
            params.livraisons_actives = request.POST.get('livraisons_actives') == 'on'

            # Rappels
            params.rappel_veille = request.POST.get('rappel_veille') == 'on'
            params.rappel_avant_1 = _entier_borne(request.POST.get('rappel_avant_1'), params.rappel_avant_1, 0, 1440)
            params.rappel_avant_2 = _entier_borne(request.POST.get('rappel_avant_2'), params.rappel_avant_2, 0, 1440)
            params.rappel_recap_heure = _heure_ou_vide(request.POST.get('rappel_recap_heure'))

            if 'logo' in request.FILES:
                params.logo = request.FILES['logo']

            params.save()
            messages.success(request, "✅ Paramètres sauvegardés avec succès !")
            return redirect('dashboard')
        except Exception as e:
            messages.error(request, f"❌ Erreur : {str(e)}")

    return render(request, 'parametres.html', {'params': params, 'est_gerant': True})

@login_required
def a_propos(request):
    from .licence_utils import get_license_info
    return render(request, "parametres/a_propos.html", {
        "licence": get_license_info(),
        "identite_connue": identite_connue(),
        "est_gerant": est_gerant(request.user)
    })


@require_POST
def renouveler_licence(request):
    """Bouton « Renouveler ma licence » : redemande la clé avec l'identité mémorisée (aucune ressaisie).
    Accessible licence valide ou expirée (voir LicenceMiddleware). L'identité n'est demandée qu'une fois, pour
    une licence activée avant cette fonction."""
    resultat = renouveler(request.POST.get('nom', '').strip(), request.POST.get('telephone', '').strip())
    statut = resultat["status"]
    if statut == "renewed":
        messages.success(request, "✅ " + resultat["message"])
        return redirect('dashboard')
    if statut in ("unchanged", "pending", "offline"):
        messages.info(request, resultat["message"])
    else:
        messages.error(request, "❌ " + resultat["message"])
    return redirect('a_propos' if check_license() else 'activation')
# ─────────────────────────────────────────────
# GESTION DES UTILISATEURS (Gérant uniquement)
# ─────────────────────────────────────────────

@login_required
@gerant_required
def vue_liste_utilisateurs(request):
    """Liste des techniciens."""
    techniciens = ProfilTechnicien.objects.all()
    return render(request, 'utilisateurs/liste.html', {
        'techniciens': techniciens,
        'est_gerant': True,
    })


@login_required
@gerant_required
def vue_creer_technicien(request):
    """Création d'une fiche technicien (plus de compte utilisateur)."""
    if request.method == 'POST':
        try:
            nom = request.POST.get('nom')
            prenom = request.POST.get('prenom', '')
            telephone = request.POST.get('telephone', '')
            specialite = request.POST.get('specialite', '')
            couleur = request.POST.get('couleur_agenda', '#3B82F6')

            ProfilTechnicien.objects.create(
                nom=nom,
                prenom=prenom,
                telephone=telephone,
                specialite=specialite,
                couleur_agenda=couleur
            )
            messages.success(request, f"✅ Technicien '{prenom} {nom}' créé avec succès !")
            return redirect('liste_utilisateurs')
        except Exception as e:
            messages.error(request, f"❌ Erreur : {str(e)}")

    return render(request, 'utilisateurs/creer.html', {'est_gerant': True})


@login_required
@gerant_required
def vue_partager_planning(request, tech_id):
    """Génère un lien WhatsApp avec le planning du technicien."""
    tech = get_object_or_404(ProfilTechnicien, pk=tech_id)
    periode = request.GET.get('periode', 'jour') # 'jour' ou 'semaine'

    aujourd_hui = timezone.now().date()

    if periode == 'semaine':
        fin = aujourd_hui + timedelta(days=7)
        rdvs = RendezVous.objects.filter(
            technicien=tech,
            date_debut__date__range=[aujourd_hui, fin]
        ).order_by('date_debut')
        titre_msg = f"*Mon planning de la semaine* ({aujourd_hui.strftime('%d/%m')} au {fin.strftime('%d/%m')})"
    else:
        rdvs = RendezVous.objects.filter(
            technicien=tech,
            date_debut__date=aujourd_hui
        ).order_by('date_debut')
        titre_msg = f"*Mon planning du jour* ({aujourd_hui.strftime('%d/%m/%Y')})"

    if not rdvs.exists():
        messages.info(request, "Aucun rendez-vous trouvé pour cette période.")
        return redirect('liste_utilisateurs')

    lignes = [titre_msg, ""]
    for r in rdvs:
        heure = timezone.localtime(r.date_debut).strftime("%H:%M")
        lignes.append(f"• {heure} : *{r.titre}*")
        lignes.append(f"  Client : {r.client.nom_complet}")
        lignes.append(f"  Lieu : {r.adresse_effective}")
        lignes.append("")

    import urllib.parse
    message = "\n".join(lignes)
    lien = f"https://wa.me/{tech.numero_whatsapp}?text={urllib.parse.quote(message)}"

    return redirect(lien)


# ─────────────────────────────────────────────
# VUE HTMX : CALCUL TTC EN TEMPS RÉEL
# ─────────────────────────────────────────────

def htmx_calculer_ttc(request):
    """Calcule le TTC en temps réel pour l'affichage HTMX."""
    try:
        ht = Decimal(request.GET.get('montant_ht', '0').replace(',', '.'))
        tva = Decimal(request.GET.get('taux_tva', '18').replace(',', '.'))
        params = ParametresEntreprise.get_instance()
        montant_tva = arrondir(ht * tva / Decimal('100'), params.decimales)
        ttc = arrondir(ht, params.decimales) + montant_tva
        symbole = params.symbole_devise
        return HttpResponse(
            f'<span class="text-green-400 font-bold text-xl">{formater_montant(ttc, params.decimales)} {symbole}</span>'
            f'<span class="text-gray-400 text-sm ml-2">(TVA : {formater_montant(montant_tva, params.decimales)} {symbole})</span>'
        )
    except Exception:
        return HttpResponse('<span class="text-red-400">Valeur invalide</span>')
# ─────────────────────────────────────────────
# SAUVEGARDES
# ─────────────────────────────────────────────
@login_required
@gerant_required
def vue_sauvegardes(request):
    try:
        nettoyer_anciennes_sauvegardes()
    except Exception:
        pass

    if request.method == "POST":
        try:
            creer_sauvegarde("manuel")
            messages.success(request, "✅ Sauvegarde créée avec succès.")
            return redirect("sauvegardes")
        except Exception as e:
            messages.error(request, f"❌ {e}")

    return render(request, "parametres/sauvegardes.html", {
        "sauvegardes_manuel": lister_sauvegardes("manuel"),
        "sauvegardes_auto": lister_sauvegardes("auto"),
        "copies_securite": (
            [dict(f, origine="Avant un import") for f in lister_sauvegardes("securite_avant_import")]
            + [dict(f, origine="Avant une restauration") for f in lister_sauvegardes("securite_avant_restauration")]
        ),
    })


# ─────────────────────────────────────────────
# RESTAURATION
# ─────────────────────────────────────────────
def _appliquer_base(chemin, dossier_securite):
    """Valide puis applique une sauvegarde, et met le schéma à niveau (une sauvegarde
    ancienne peut ignorer des migrations récentes)."""
    from django.core.management import call_command
    restaurer_sauvegarde(chemin, dossier_securite=dossier_securite)
    call_command("migrate", interactive=False, verbosity=0)
    ParametresEntreprise.vider_cache()
    ParametresEntreprise.reparer_logo()


def _renouveler_session(request):
    """La restauration remplace toute la base, donc aussi la table des sessions : la session de
    la requête en cours disparaît. Sans nouvelle clé, Django lève SessionInterrupted à la fin de
    la requête et la WebView affiche « Bad Request (400) » alors que la restauration a réussi."""
    request.session.cycle_key()


@login_required
@gerant_required
@require_POST
def vue_restaurer_sauvegarde(request):
    try:
        chemin = resoudre_sauvegarde(request.POST.get("chemin"))
        _appliquer_base(chemin, "securite_avant_restauration")
        _renouveler_session(request)
        messages.success(
            request,
            "✅ Données restaurées. Une copie de l'état précédent a été conservée par sécurité.",
        )
        return redirect("dashboard")
    except SauvegardeInvalide as e:
        messages.error(request, f"❌ {e}")
    except Exception as e:
        messages.error(request, f"❌ Restauration impossible : {e}")
    return redirect("sauvegardes")


def _avoirs_du_mois(annee, mois, tech_id=None):
    """Montant HT des avoirs émis ce mois-là : il vient en déduction du revenu."""
    qs = DevisFacture.objects.filter(type_document='avoir', statut='emise',
                                     date_emission__year=annee, date_emission__month=mois)
    if tech_id:
        qs = qs.filter(technicien_id=tech_id)
    return qs.aggregate(total=Sum('montant_ht'))['total'] or Decimal('0.00')


@login_required
@gerant_required
def vue_statistiques(request):
    """Page des statistiques mensuelles et annuelles."""
    aujourd_hui = timezone.now().date()
    annee_courante = aujourd_hui.year

    # Filtres
    tech_id = request.GET.get('technicien')
    annee = int(request.GET.get('annee', annee_courante))

    # Query de base pour les factures payées
    # Revenu = factures payées, rattachées à l'année/au mois du PAIEMENT (et non de l'émission)
    factures = DevisFacture.objects.filter(
        type_document='facture',
        statut='payee',
    ).annotate(
        date_revenu=Coalesce('date_paiement', 'date_emission')
    ).filter(date_revenu__year=annee)

    if tech_id:
        factures = factures.filter(technicien_id=tech_id)
        tech_nom = get_object_or_404(ProfilTechnicien, pk=tech_id).nom_complet
    else:
        tech_nom = "Tous les techniciens"

    # Stats par mois
    stats_mois = []
    noms_mois = ["Jan", "Fév", "Mar", "Avr", "Mai", "Juin", "Juil", "Août", "Sep", "Oct", "Nov", "Déc"]

    for m in range(1, 13):
        f_mois = factures.filter(date_revenu__month=m)
        revenu = (f_mois.aggregate(total=Sum('montant_ht'))['total'] or Decimal('0.00')) - _avoirs_du_mois(annee, m, tech_id)
        nb = f_mois.count()
        stats_mois.append({
            'nom': noms_mois[m-1],
            'revenu': revenu,
            'nombre': nb
        })

    total_annuel = sum(s['revenu'] for s in stats_mois)
    total_interventions = sum(s['nombre'] for s in stats_mois)

    context = {
        'stats_mois': stats_mois,
        'total_annuel': total_annuel,
        'total_interventions': total_interventions,
        'annee': annee,
        'tech_nom': tech_nom,
        'techniciens': ProfilTechnicien.objects.all(),
        'est_gerant': True,
    }
    return render(request, 'stats.html', context)


@login_required
@gerant_required
def vue_graphiques(request):
    """Page des statistiques visuelles (Chart.js)."""
    aujourd_hui = timezone.now().date()
    annee_courante = aujourd_hui.year

    tech_id = request.GET.get('technicien')
    annee = int(request.GET.get('annee', annee_courante))

    # Revenu = factures payées, rattachées à l'année/au mois du PAIEMENT (et non de l'émission)
    factures = DevisFacture.objects.filter(
        type_document='facture',
        statut='payee',
    ).annotate(
        date_revenu=Coalesce('date_paiement', 'date_emission')
    ).filter(date_revenu__year=annee)

    if tech_id:
        factures = factures.filter(technicien_id=tech_id)

    # Préparation des listes pour Chart.js
    labels = ["Jan", "Fév", "Mar", "Avr", "Mai", "Jun", "Juil", "Août", "Sep", "Oct", "Nov", "Déc"]
    data_revenus = []
    data_interventions = []

    for m in range(1, 13):
        f_mois = factures.filter(date_revenu__month=m)
        revenu = (f_mois.aggregate(total=Sum('montant_ht'))['total'] or Decimal('0.00')) - _avoirs_du_mois(annee, m, tech_id)
        data_revenus.append(float(revenu))
        data_interventions.append(f_mois.count())

    context = {
        'labels': labels,
        'data_revenus': data_revenus,
        'data_interventions': data_interventions,
        'annee': annee,
        'techniciens': ProfilTechnicien.objects.all(),
        'est_gerant': True,
    }
    return render(request, 'graphiques.html', context)


@login_required
@gerant_required
def vue_telecharger_sauvegarde(request):
    """Envoie un fichier de sauvegarde (export Cloud). Seul un nom présent dans backups/ est accepté."""
    try:
        path = resoudre_sauvegarde(request.GET.get('chemin'))
    except SauvegardeInvalide as e:
        messages.error(request, f"❌ {e}")
        return redirect('sauvegardes')

    return FileResponse(
        open(path, 'rb'),
        as_attachment=True,
        filename=path.name,
        content_type='application/x-sqlite3',
    )


@login_required
@gerant_required
def vue_importer_sauvegarde_fichier(request):
    """Reçoit un fichier SQLite, le contrôle, puis remplace les données actuelles.

    Le contrôle porte sur le CONTENU (en-tête « SQLite format 3 » + intégrité), pas sur l'extension :
    un fichier renommé par WhatsApp, Bluetooth ou un gestionnaire de fichiers (.bin, sans extension...)
    est accepté s'il est une vraie base."""
    if request.method != 'POST':
        return redirect('sauvegardes')
    try:
        fichier = request.FILES.get('fichier_db')
    except (MultiPartParserError, SuspiciousOperation):
        messages.error(request, "❌ Le fichier n'a pas été reçu en entier. Réessayez avec le bouton "
                                "« Choisir la sauvegarde » (envoi direct depuis l'application).")
        return redirect('sauvegardes')
    if not fichier:
        messages.error(request, "❌ Aucun fichier reçu.")
        return redirect('sauvegardes')

    tmp_dir = Path(settings.DATA_DIR) / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp = tmp_dir / f"import_{datetime.now().strftime('%Y%m%d_%H%M%S')}.sqlite3"
    try:
        with open(tmp, 'wb') as dest:
            for chunk in fichier.chunks():
                dest.write(chunk)
        return _importer_depuis(request, tmp)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass


def _importer_depuis(request, chemin):
    try:
        _appliquer_base(chemin, "securite_avant_import")
        _renouveler_session(request)
        messages.success(request, "✅ Données importées. L'état précédent a été conservé par sécurité.")
        return redirect('dashboard')
    except SauvegardeInvalide as e:
        messages.error(request, f"❌ Import refusé : {e}")
    except Exception as e:
        messages.error(request, f"❌ Erreur lors de l'import : {str(e)}")
    return redirect('sauvegardes')


_NOM_IMPORT = re.compile(r"^import_android_\d{8}_\d{6}\.sqlite3$")


@login_required
@gerant_required
@require_POST
def vue_importer_sauvegarde_locale(request):
    """Importe un fichier que l'application Android a lui-même copié dans le dossier tmp
    (sélecteur natif) : évite le téléversement par la WebView, qui échoue sur certains fichiers."""
    nom = request.POST.get('nom', '')
    if not _NOM_IMPORT.match(nom):
        messages.error(request, "❌ Fichier d'import invalide.")
        return redirect('sauvegardes')
    chemin = Path(settings.DATA_DIR) / "tmp" / nom
    if not chemin.is_file():
        messages.error(request, "❌ Fichier introuvable : choisissez-le à nouveau.")
        return redirect('sauvegardes')
    try:
        return _importer_depuis(request, chemin)
    finally:
        try:
            chemin.unlink()
        except OSError:
            pass


@login_required
@gerant_required
@require_POST
def htmx_supprimer_sauvegarde(request):
    """Supprime un fichier de sauvegarde via HTMX."""
    try:
        path = resoudre_sauvegarde(request.POST.get('chemin'))
        path.unlink()
        messages.success(request, "🗑️ Sauvegarde supprimée.")
    except SauvegardeInvalide as e:
        messages.error(request, f"❌ {e}")

    response = HttpResponse()
    response['HX-Refresh'] = "true"
    return response


def vue_activation(request):
    """Gère l'affichage et le traitement de la page d'activation."""
    if check_license():
        return redirect('dashboard')

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'activate_key':
            key = request.POST.get('license_key', '').strip().upper()
            if save_license(key):
                messages.success(request, "✅ Application activée avec succès !")
                return redirect('dashboard')
            else:
                messages.error(request, "❌ Clé invalide pour cet appareil, ou ancien format. Seules les clés v4 émises par le portail KIS sont acceptées : demandez-en une nouvelle.")

    context = {
        'display_id': get_display_id(),
        'identite_connue': identite_connue(),
        'est_gerant': False, # Pour masquer les menus si base.html les utilise
    }
    return render(request, 'auth/activation.html', context)


@require_POST
def htmx_verifier_activation(request):
    """
    Contacte le serveur KIS Core pour tenter une activation automatique
    ou enregistrer la demande.
    """
    nom = request.POST.get('nom', '').strip()
    telephone = request.POST.get('telephone', '').strip()
    machine_id = get_machine_id()

    payload = {
        "machine_id": machine_id,
        "nom": nom,
        "telephone": telephone,
        "produit": "KIS Planner",
        # 4 : Planner sait lire les clés signées Ed25519 (si le module connaît la clé publique du portail).
        "key_version": best_key_version(PROFIL),
    }

    try:
        url = "https://kissima.pythonanywhere.com/api/v1/activate/"
        headers = {"Content-Type": "application/json"}
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")

        csrf_token = get_token(request)
        with urllib.request.urlopen(req, timeout=10) as response:
            status_code = response.getcode()
            data = json.loads(response.read().decode("utf-8"))

            if status_code == 200 and data.get("status") == "success":
                key = data.get("licence")
                if save_license(key):
                    # Mémorisée pour que « Renouveler » n'ait plus jamais à les redemander.
                    memoriser_identite(nom, telephone)
                    return HttpResponse(
                        '<div class="text-center py-8 space-y-4 animate-pulse">'
                        '   <div class="text-4xl">✅</div>'
                        '   <p class="text-emerald-400 font-bold">Activation réussie !</p>'
                        '   <p class="text-slate-500 text-xs">Redirection vers le tableau de bord...</p>'
                        '</div>'
                        '<script>setTimeout(() => window.location.href="/dashboard/", 2000)</script>'
                    )

            # CAS EN ATTENTE (PENDING) : On affiche les instructions et le bouton de vérification
            # On conserve le nom et le téléphone dans des champs cachés
            return HttpResponse(
                f'<div class="space-y-6 animate-fade-in">'
                f'   <div class="bg-blue-900/30 border border-blue-700/50 p-4 rounded-2xl">'
                f'       <p class="text-blue-200 text-[10px] font-bold uppercase mb-3 text-center tracking-widest">Étape 2 : Règlement</p>'
                f'       <div class="space-y-2 text-xs text-blue-100/80 leading-relaxed text-center">'
                f'           <p>Veuillez effectuer votre paiement Mobile Money :</p>'
                f'           <p>📱 <b>Orange Money :</b> 76 41 36 30</p>'
                f'           <p>📱 <b>Moov Money :</b> 69 80 13 21</p>'
                f'           <p>🌊 <b>Wave :</b> 69 80 13 21</p>'
                f'       </div>'
                f'   </div>'
                f'   <form hx-post="{reverse("htmx_verifier_activation")}" hx-target="#activation-form-container" hx-swap="innerHTML" class="space-y-4">'
                f'       <input type="hidden" name="csrfmiddlewaretoken" value="{csrf_token}">'
                f'       <input type="hidden" name="nom" value="{nom}">'
                f'       <input type="hidden" name="telephone" value="{telephone}">'
                f'       <p class="text-[10px] text-slate-500 text-center italic leading-tight">Une fois le transfert effectué, cliquez ci-dessous pour vérifier votre statut en ligne :</p>'
                f'       <button type="submit" class="w-full bg-emerald-600 hover:bg-emerald-500 text-white font-bold py-4 rounded-xl shadow-lg shadow-emerald-900/20 transition-all flex items-center justify-center gap-2">'
                f'           <span>Vérifier mon paiement</span>'
                f'           <div class="htmx-indicator animate-spin h-4 w-4 border-2 border-white/30 border-t-white rounded-full"></div>'
                f'       </button>'
                f'   </form>'
                f'</div>'
            )

    except urllib.error.HTTPError as e:
        return HttpResponse(
            f'<div class="bg-red-900/40 border border-red-500/50 p-4 rounded-2xl text-red-200 text-[10px] text-center mb-4">'
            f'❌ Erreur Serveur : Code {e.code}</div>'
            f'<button onclick="window.location.reload()" class="w-full bg-slate-700 text-white py-3 rounded-xl text-xs font-bold mt-2">Réessayer</button>'
        )
    except Exception as e:
        return HttpResponse(
            f'<div class="bg-red-900/40 border border-red-500/50 p-4 rounded-2xl text-red-200 text-[10px] text-center mb-4">'
            f'❌ Erreur réseau : {str(e)}</div>'
            f'<button onclick="window.location.reload()" class="w-full bg-slate-700 text-white py-3 rounded-xl text-xs font-bold mt-2">Réessayer</button>'
        )

# ─────────────────────────────────────────────
# CODE PIN (verrouillage optionnel)
# ─────────────────────────────────────────────

MAX_ESSAIS_PIN = 5
PAUSE_PIN_S = 30


def _pin_valide(texte):
    return bool(re.fullmatch(r"\d{4,8}", texte or ""))


def vue_verrou(request):
    """Écran de saisie du code PIN (hors verrou lui-même)."""
    from django.contrib.auth.hashers import check_password
    import time
    params = ParametresEntreprise.get_instance()
    suite = request.GET.get("next") or request.POST.get("next") or "/"
    if not suite.startswith("/") or suite.startswith("//") or suite.startswith("/verrou/"):
        suite = "/"
    erreur = ""
    if not params.code_pin_hash:
        return redirect(suite)
    if request.method == "POST":
        bloque_jusqua = request.session.get("pin_bloque_jusqua", 0)
        if time.time() < bloque_jusqua:
            erreur = f"Trop d'essais. Réessayez dans {int(bloque_jusqua - time.time()) + 1} s."
        elif check_password(request.POST.get("pin", ""), params.code_pin_hash):
            request.session["pin_derniere_activite"] = time.time()
            request.session["pin_essais"] = 0
            return redirect(suite)
        else:
            essais = request.session.get("pin_essais", 0) + 1
            request.session["pin_essais"] = essais
            erreur = "Code incorrect."
            if essais >= MAX_ESSAIS_PIN:
                request.session["pin_bloque_jusqua"] = time.time() + PAUSE_PIN_S
                request.session["pin_essais"] = 0
                erreur = f"Trop d'essais. Réessayez dans {PAUSE_PIN_S} s."
    return render(request, "auth/verrou.html", {"erreur": erreur, "suite": suite})


@login_required
@gerant_required
def vue_code_pin(request):
    """Définir, changer ou retirer le code PIN."""
    from django.contrib.auth.hashers import check_password, make_password
    import time
    params = ParametresEntreprise.get_instance()
    if request.method == "POST":
        action = request.POST.get("action")
        if params.code_pin_hash and not check_password(request.POST.get("actuel", ""), params.code_pin_hash):
            messages.error(request, "❌ Code actuel incorrect.")
        elif action == "retirer":
            params.code_pin_hash = ""
            params.save()
            messages.success(request, "🔓 Verrouillage désactivé.")
            return redirect("parametres")
        else:
            nouveau = request.POST.get("nouveau", "")
            if not _pin_valide(nouveau):
                messages.error(request, "❌ Le code doit contenir 4 à 8 chiffres.")
            elif nouveau != request.POST.get("confirmation", ""):
                messages.error(request, "❌ Les deux codes ne sont pas identiques.")
            else:
                params.code_pin_hash = make_password(nouveau)
                params.save()
                request.session["pin_derniere_activite"] = time.time()
                messages.success(request, "🔒 Code PIN enregistré. Notez-le : il ne peut pas être récupéré.")
                return redirect("parametres")
    return render(request, "parametres/code_pin.html", {"pin_actif": bool(params.code_pin_hash), "est_gerant": True})
