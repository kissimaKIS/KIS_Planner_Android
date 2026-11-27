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
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_POST, require_http_methods
from django.db.models import Q, Sum, Count
from decimal import Decimal
from datetime import date, datetime, timedelta
from pathlib import Path
from .backup_utils import creer_sauvegarde
from .backup_utils import restaurer_sauvegarde
from .models import (
    ParametresEntreprise, ProfilTechnicien,
    Client, RendezVous, DevisFacture, Livraison
)
from django.conf import settings
from .pdf_generator import generer_pdf_facture
from .decorators import gerant_required
from .backup_utils import (
    creer_sauvegarde_auto,
    nettoyer_anciennes_sauvegardes,
)


from .licence_utils import (
    get_display_id, get_machine_id, save_license, check_license,
    get_remaining_days, generate_signature
)
from kis_license_client import best_key_version
from .licence_utils import PROFIL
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
            'rdv_en_attente': rdv_aujourd_hui.filter(statut__in=['planifie', 'en_cours']).count(),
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
    if filtre_statut:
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

    context = {
        'rdv': rdv,
        'est_gerant': est_gerant(user),
        'facture': rdv.facture_associee,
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

    if rdv.statut in ['planifie', 'en_cours']:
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


@login_required
@gerant_required
def vue_creer_rdv(request):
    """Création d'un rendez-vous (Gérant uniquement)."""
    if request.method == 'POST':
        try:
            tech_id = request.POST.get('technicien')
            client_id = request.POST.get('client')
            technicien = get_object_or_404(ProfilTechnicien, pk=tech_id)
            client = get_object_or_404(Client, pk=client_id)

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
    if request.method == 'POST':
        try:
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
        except Exception as e:
            messages.error(request, f"❌ Erreur : {str(e)}")

    return render(request, 'clients/creer.html', {'est_gerant': True})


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

@login_required
def vue_liste_factures(request):
    """Liste des factures/devis avec filtrage par rôle."""
    user = request.user
    filtre_type = request.GET.get('type', '')
    filtre_statut = request.GET.get('statut', '')

    if est_gerant(user):
        factures_qs = DevisFacture.objects.all().select_related('client', 'technicien')
    else:
        profil = get_profil_technicien(user)
        if not profil:
            return redirect('dashboard')
        factures_qs = DevisFacture.objects.filter(technicien=profil).select_related('client')

    if filtre_type:
        factures_qs = factures_qs.filter(type_document=filtre_type)
    if filtre_statut:
        factures_qs = factures_qs.filter(statut=filtre_statut)

    factures_qs = factures_qs.order_by('-date_emission')

    context = {
        'factures': factures_qs,
        'filtre_type': filtre_type,
        'filtre_statut': filtre_statut,
        'est_gerant': est_gerant(user),
    }
    return render(request, 'facturation/liste.html', context)


@login_required
def vue_creer_facture(request, rdv_id=None):
    """
    Création d'une facture, optionnellement liée à un RDV.
    Accessible aux techniciens pour leurs propres RDV terminés.
    """
    user = request.user
    rdv = None
    params = ParametresEntreprise.get_instance()

    if rdv_id:
        if est_gerant(user):
            rdv = get_object_or_404(RendezVous, pk=rdv_id)
        else:
            profil = get_profil_technicien(user)
            rdv = get_object_or_404(RendezVous, pk=rdv_id, technicien=profil, statut='termine')

    if request.method == 'POST':
        try:
            # Récupération du technicien
            if est_gerant(user):
                tech_id = request.POST.get('technicien')
                technicien = get_object_or_404(ProfilTechnicien, pk=tech_id)
            else:
                technicien = get_profil_technicien(user)

            client_id = request.POST.get('client')
            client = get_object_or_404(Client, pk=client_id)
            montant_ht = Decimal(request.POST.get('montant_ht', '0').replace(',', '.'))
            taux_tva = Decimal(request.POST.get('taux_tva', str(params.taux_tva)).replace(',', '.'))
            type_doc = request.POST.get('type_document', 'facture')
            statut = request.POST.get('statut', 'emise')

            # Normalisation métier

            if type_doc == 'devis':
                statuts_autorises = [
                    'brouillon',
                    'envoye',
                    'accepte',
                    'refuse',
                    'expire'
                ]

                if statut not in statuts_autorises:
                    statut = 'brouillon'

            elif type_doc == 'facture':
                statuts_autorises = [
                    'brouillon',
                    'emise',
                    'payee',
                    'en_retard',
                    'annulee'
                ]

                if statut not in statuts_autorises:
                    statut = 'emise'

            moyen_paiement = request.POST.get('moyen_paiement', '')
            date_paiement = request.POST.get('date_paiement') or None

            # Un devis ne gère pas les paiements

            if type_doc == 'devis':
                moyen_paiement = ''
                date_paiement = None

            facture = DevisFacture.objects.create(
                type_document=type_doc,
                rendez_vous=rdv,
                client=client,
                technicien=technicien,
                description_travaux=request.POST.get('description_travaux', ''),
                montant_ht=montant_ht,
                taux_tva_applique=taux_tva,
                statut=statut,
                moyen_paiement=moyen_paiement,
                notes=request.POST.get('notes', ''),
                date_emission=request.POST.get('date_emission', date.today()),
                date_echeance=request.POST.get('date_echeance') or None,
                date_paiement=date_paiement,
            )
            messages.success(request, f"✅ {facture.get_type_document_display()} {facture.numero} créée avec succès !")
            return redirect('detail_facture', facture_id=facture.pk)
        except Exception as e:
            messages.error(request, f"❌ Erreur lors de la création : {str(e)}")

    # Pré-remplissage depuis le RDV
    client_defaut = rdv.client if rdv else None
    technicien_defaut = rdv.technicien if rdv else get_profil_technicien(user)

    context = {
        'rdv': rdv,
        'client_defaut': client_defaut,
        'technicien_defaut': technicien_defaut,
        'clients': Client.objects.all().order_by('nom'),
        'techniciens': ProfilTechnicien.objects.filter(actif=True) if est_gerant(user) else None,
        'params': params,
        'taux_tva': params.taux_tva,
        'moyen_paiement_choices': DevisFacture.MOYEN_PAIEMENT,
        'est_gerant': est_gerant(user),
        'aujourd_hui': date.today().isoformat(),
    }
    return render(request, 'facturation/creer.html', context)


@login_required
def vue_detail_facture(request, facture_id):
    """Détail d'une facture avec boutons WhatsApp et PDF."""
    user = request.user
    params = ParametresEntreprise.get_instance()

    if est_gerant(user):
        facture = get_object_or_404(DevisFacture, pk=facture_id)
    else:
        profil = get_profil_technicien(user)
        facture = get_object_or_404(DevisFacture, pk=facture_id, technicien=profil)

    # Génération du message WhatsApp pré-rempli
    symbole = params.symbole_devise
    msg_whatsapp = (
        f"Bonjour {facture.client.prenom or facture.client.nom},\n\n"
        f"Veuillez trouver ci-joint votre {facture.get_type_document_display()} "
        f"N°{facture.numero} d'un montant de {facture.montant_ttc}{symbole} TTC.\n\n"
        f"Cordialement,\n{params.responsable or params.nom_entreprise}"
    )
    import urllib.parse
    lien_whatsapp = f"https://wa.me/{facture.client.numero_whatsapp}?text={urllib.parse.quote(msg_whatsapp)}"

    context = {
        'facture': facture,
        'params': params,
        'lien_whatsapp': lien_whatsapp,
        'est_gerant': est_gerant(user),
    }
    return render(request, 'facturation/detail.html', context)


@login_required
@require_POST
def htmx_changer_statut_facture(request, facture_id):
    """Vue HTMX : changer le statut d'une facture."""
    user = request.user
    if est_gerant(user):
        facture = get_object_or_404(DevisFacture, pk=facture_id)
    else:
        profil = get_profil_technicien(user)
        facture = get_object_or_404(DevisFacture, pk=facture_id, technicien=profil)

    nouveau_statut = request.POST.get('statut')
    anciens_statuts_valides = ['brouillon', 'emise', 'payee', 'en_retard', 'annulee', 'envoye', 'accepte', 'refuse']

    autorise = False

    # FACTURES

    if facture.type_document == "facture":

        if facture.statut == "brouillon" and nouveau_statut in ["emise", "annulee"]:
            autorise = True

        elif facture.statut == "emise" and nouveau_statut in ["payee", "annulee"]:
            autorise = True

    # DEVIS

    elif facture.type_document == "devis":

        if facture.statut == "brouillon" and nouveau_statut in ["envoye", "refuse"]:
            autorise = True

        elif facture.statut == "envoye" and nouveau_statut in ["accepte", "refuse"]:
            autorise = True

    if autorise:

        facture.statut = nouveau_statut

        if nouveau_statut == "payee":
            facture.date_paiement = date.today()

        facture.save()

        messages.success(
            request,
            f"✅ Statut mis à jour : {facture.get_statut_display() if hasattr(facture,'get_statut_display') else nouveau_statut}"
        )

    else:

        messages.error(
            request,
            "❌ Transition de statut non autorisée."
        )

    return render(request, 'partials/facture_statut.html', {'facture': facture, 'est_gerant': est_gerant(user)})


@login_required
def vue_telecharger_pdf(request, facture_id):
    """Génère et retourne le PDF de la facture via ReportLab."""
    user = request.user
    if est_gerant(user):
        facture = get_object_or_404(DevisFacture, pk=facture_id)
    else:
        profil = get_profil_technicien(user)
        facture = get_object_or_404(DevisFacture, pk=facture_id, technicien=profil)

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
            params.devise = request.POST.get('devise', 'EUR')
            params.symbole_devise = request.POST.get('symbole_devise', '€')
            taux_str = request.POST.get('taux_tva', '').strip()

            if not taux_str:
                taux_str = '18.00'

            try:
                params.taux_tva = Decimal(
                    taux_str.replace(',', '.')
                )
            except Exception:
                params.taux_tva = Decimal('20.00')
            params.mentions_legales = request.POST.get('mentions_legales', '')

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
        "est_gerant": est_gerant(request.user)
    })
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
        tva = Decimal(request.GET.get('taux_tva', '20').replace(',', '.'))
        montant_tva = (ht * tva / Decimal('100')).quantize(Decimal('0.01'))
        ttc = (ht + montant_tva).quantize(Decimal('0.01'))
        params = ParametresEntreprise.get_instance()
        symbole = params.symbole_devise
        return HttpResponse(
            f'<span class="text-green-400 font-bold text-xl">{ttc} {symbole}</span>'
            f'<span class="text-gray-400 text-sm ml-2">(TVA : {montant_tva} {symbole})</span>'
        )
    except Exception:
        return HttpResponse('<span class="text-red-400">Valeur invalide</span>')
# ─────────────────────────────────────────────
# SAUVEGARDES
# ─────────────────────────────────────────────
@login_required
def vue_sauvegardes(request):
    # Nettoyage automatique au chargement (on garde les 15 plus récentes)
    try:
        nettoyer_anciennes_sauvegardes(nb_max=15)
    except:
        pass

    if request.method == "POST":
        try:
            creer_sauvegarde("manuel")
            messages.success(
                request,
                "✅ Sauvegarde créée avec succès."
            )
            return redirect("sauvegardes")

        except Exception as e:
            messages.error(
                request,
                f"❌ {e}"
            )

    backup_root = Path(settings.DATA_DIR) / "backups"
   
    sauvegardes_manuel = []

    for f in sorted(
        (backup_root / "manuel").glob("*.sqlite3"),
        reverse=True
    ):
        sauvegardes_manuel.append({
            "nom": f.name,
            "taille": round(f.stat().st_size / 1024 / 1024, 2),
            "date": datetime.fromtimestamp(
                f.stat().st_mtime
            ).strftime("%d/%m/%Y %H:%M"),
            "chemin": str(f),
        })

    sauvegardes_auto = []

    for f in sorted(
        (backup_root / "auto").glob("*.sqlite3"),
        reverse=True
    ):
        sauvegardes_auto.append({
            "nom": f.name,
            "taille": round(f.stat().st_size / 1024 / 1024, 2),
            "date": datetime.fromtimestamp(
                f.stat().st_mtime
            ).strftime("%d/%m/%Y %H:%M"),
            "chemin": str(f),
        })

    context = {
        "sauvegardes_manuel": sauvegardes_manuel,
        "sauvegardes_auto": sauvegardes_auto,
        
    }

    return render(
        request,
        "parametres/sauvegardes.html",
        context
    )
# ─────────────────────────────────────────────
# RESTAURATION
# ─────────────────────────────────────────────
@login_required
def vue_restaurer_sauvegarde(request):

    if request.method == "POST":

        try:
            chemin = request.POST.get("chemin")
            creer_sauvegarde("manuel")
            restaurer_sauvegarde(chemin)

            logout(request)

            return redirect("connexion")

        except Exception as e:

            messages.error(
                request,
                f"❌ {e}"
            )

    return redirect("sauvegardes")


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
    factures = DevisFacture.objects.filter(
        type_document='facture',
        statut='payee',
        date_emission__year=annee
    )

    if tech_id:
        factures = factures.filter(technicien_id=tech_id)
        tech_nom = get_object_or_404(ProfilTechnicien, pk=tech_id).nom_complet
    else:
        tech_nom = "Tous les techniciens"

    # Stats par mois
    stats_mois = []
    noms_mois = ["Jan", "Fév", "Mar", "Avr", "Mai", "Juin", "Juil", "Août", "Sep", "Oct", "Nov", "Déc"]

    for m in range(1, 13):
        f_mois = factures.filter(date_emission__month=m)
        revenu = f_mois.aggregate(total=Sum('montant_ht'))['total'] or Decimal('0.00')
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

    factures = DevisFacture.objects.filter(
        type_document='facture',
        statut='payee',
        date_emission__year=annee
    )

    if tech_id:
        factures = factures.filter(technicien_id=tech_id)

    # Préparation des listes pour Chart.js
    labels = ["Jan", "Fév", "Mar", "Avr", "Mai", "Jun", "Juil", "Août", "Sep", "Oct", "Nov", "Déc"]
    data_revenus = []
    data_interventions = []

    for m in range(1, 13):
        f_mois = factures.filter(date_emission__month=m)
        revenu = f_mois.aggregate(total=Sum('montant_ht'))['total'] or Decimal('0.00')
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
    """Permet de télécharger un fichier de sauvegarde pour export Cloud."""
    chemin = request.GET.get('chemin')
    if not chemin:
        return redirect('sauvegardes')

    path = Path(chemin)
    if not path.exists():
        messages.error(request, "Fichier introuvable.")
        return redirect('sauvegardes')

    with open(path, 'rb') as f:
        response = HttpResponse(f.read(), content_type='application/x-sqlite3')
        response['Content-Disposition'] = f'attachment; filename="{path.name}"'
        return response


@login_required
@gerant_required
def vue_importer_sauvegarde_fichier(request):
    """Reçoit un fichier SQLite et remplace la base actuelle."""
    if request.method == 'POST' and request.FILES.get('fichier_db'):
        fichier = request.FILES['fichier_db']

        # Validation basique
        if not fichier.name.endswith('.sqlite3'):
            messages.error(request, "Format de fichier invalide. Utilisez un fichier .sqlite3")
            return redirect('sauvegardes')

        try:
            # On fait une sauvegarde de sécurité avant l'import
            creer_sauvegarde("securite_avant_import")

            # Remplacement de la base
            from .backup_utils import _chemin_db
            destination = _chemin_db()

            with open(destination, 'wb+') as dest:
                for chunk in fichier.chunks():
                    dest.write(chunk)

            # Page de transition pour éviter l'écran d'erreur de connexion
            return HttpResponse(
                '<!DOCTYPE html>'
                '<html lang="fr"><head><meta charset="UTF-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1.0">'
                '<script src="https://cdn.tailwindcss.com"></script>'
                '</head>'
                '<body class="bg-[#0f172a] h-screen flex items-center justify-center p-6 text-center">'
                '  <div class="space-y-6">'
                '    <div class="animate-spin rounded-full h-16 w-16 border-t-2 border-b-2 border-blue-500 mx-auto"></div>'
                '    <h1 class="text-white text-xl font-bold">Restauration réussie</h1>'
                '    <p class="text-slate-400 text-sm">L\'application redémarre pour appliquer vos données...</p>'
                '  </div>'
                '  <script>'
                '    setTimeout(() => { window.location.href = "/"; }, 3000);'
                '  </script>'
                '</body></html>'
            )
        except Exception as e:
            messages.error(request, f"❌ Erreur lors de l'import : {str(e)}")

    return redirect('sauvegardes')


@login_required
@gerant_required
@require_POST
def htmx_supprimer_sauvegarde(request):
    """Supprime un fichier de sauvegarde via HTMX."""
    chemin = request.POST.get('chemin')
    if chemin:
        path = Path(chemin)
        if path.exists():
            path.unlink()
            messages.success(request, "🗑️ Sauvegarde supprimée.")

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
                messages.error(request, "❌ Clé de licence invalide pour cet appareil.")

    context = {
        'display_id': get_display_id(),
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