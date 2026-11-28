"""
TechPlanner - Règles métier des devis et factures (hors vues).

Tout ce qui change l'état d'un document passe ici : statuts automatiques, paiements,
conversion devis -> facture, duplication. Les vues ne font que lire le formulaire et appeler.
"""

import urllib.parse
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .formats import formater_montant
from .models import DevisFacture, LigneDocument, Paiement, ProfilTechnicien


def maj_statuts_automatiques(aujourd_hui=None):
    """Devis envoyés dont la validité est dépassée -> 'expiré' ;
    factures à encaisser dont l'échéance est dépassée -> 'en retard'. Retourne le nombre de changements."""
    aujourd_hui = aujourd_hui or timezone.localdate()
    devis = DevisFacture.objects.filter(
        type_document='devis', statut='envoye', date_validite__lt=aujourd_hui
    ).update(statut='expire')
    factures = DevisFacture.objects.filter(
        type_document='facture', statut__in=['emise', 'partielle'], date_echeance__lt=aujourd_hui
    ).update(statut='en_retard')
    return devis + factures


def remplacer_lignes(doc, lignes):
    """Remplace toutes les lignes du document puis recalcule le total HT.
    `lignes` : liste de dict(designation, quantite, prix_unitaire)."""
    with transaction.atomic():
        doc.lignes.all().delete()
        LigneDocument.objects.bulk_create([
            LigneDocument(document=doc, ordre=i, **ligne) for i, ligne in enumerate(lignes)
        ])
        doc.recalculer_totaux()


def _copier_lignes(source, cible):
    remplacer_lignes(cible, [
        {'designation': l.designation, 'quantite': l.quantite, 'prix_unitaire': l.prix_unitaire}
        for l in source.lignes.all()
    ])


def enregistrer_paiement(facture, montant, date_paiement=None, moyen='', note=''):
    """Enregistre un versement (acompte ou solde) et met le statut à jour."""
    if not facture.peut_encaisser:
        raise ValidationError("Cette facture ne peut pas recevoir de paiement dans son état actuel.")
    montant = Decimal(montant)
    if montant <= 0:
        raise ValidationError("Le montant du paiement doit être positif.")
    solde = facture.solde_restant
    if montant > solde:
        raise ValidationError(
            f"Le montant dépasse le reste à payer ({formater_montant(solde, facture.decimales)})."
        )
    with transaction.atomic():
        paiement = Paiement.objects.create(
            facture=facture, montant=montant,
            date=date_paiement or timezone.localdate(), moyen=moyen, note=note,
        )
        if moyen:
            facture.moyen_paiement = moyen
        facture.date_paiement = paiement.date
        facture.statut = 'payee' if montant >= solde else 'partielle'
        facture.save()
    return paiement


def convertir_devis_en_facture(devis):
    """Retourne (facture, creee). Un devis ne se convertit qu'une fois : tant qu'une facture
    non annulée en est issue, c'est elle qui est retournée."""
    if devis.type_document != 'devis':
        raise ValidationError("Seul un devis peut être converti en facture.")
    if devis.statut != 'accepte':
        raise ValidationError("Seul un devis accepté peut être converti en facture.")
    existante = devis.facture_derivee
    if existante:
        return existante, False
    with transaction.atomic():
        facture = DevisFacture.objects.create(
            type_document='facture',
            rendez_vous=devis.rendez_vous,
            client=devis.client,
            technicien=devis.technicien,
            document_origine=devis,
            description_travaux=devis.description_travaux,
            notes=devis.notes,
            remise_pourcent=devis.remise_pourcent,
            taux_tva_applique=devis.taux_tva_applique,
            statut='brouillon',  # à relire avant de l'émettre
        )
        _copier_lignes(devis, facture)
    return facture, True


def dupliquer_document(doc):
    """Copie en brouillon (nouveau numéro, nouvelles dates) : c'est ainsi qu'on corrige un
    document déjà émis (annuler l'ancien, dupliquer, corriger, émettre)."""
    with transaction.atomic():
        copie = DevisFacture.objects.create(
            type_document=doc.type_document,
            rendez_vous=doc.rendez_vous,
            client=doc.client,
            technicien=doc.technicien,
            description_travaux=doc.description_travaux,
            notes=doc.notes,
            remise_pourcent=doc.remise_pourcent,
            taux_tva_applique=doc.taux_tva_applique,
            statut='brouillon',
        )
        _copier_lignes(doc, copie)
    return copie


def technicien_par_defaut():
    """Mode « je travaille seul » : le premier technicien actif, créé au besoin."""
    tech = ProfilTechnicien.objects.filter(actif=True).order_by('id').first()
    return tech or ProfilTechnicien.objects.create(nom="Moi")


def message_document(facture, params, pdf_joint=False):
    """Texte WhatsApp d'un devis/facture. `pdf_joint` : le PDF part avec le message (partage natif) ;
    sinon on ne prétend pas qu'il est joint (un lien wa.me ne peut pas joindre de fichier)."""
    symbole = params.symbole_devise
    ttc = formater_montant(facture.montant_ttc, facture.decimales)
    texte = (
        f"Bonjour {facture.client.prenom or facture.client.nom},\n\n"
        f"Votre {facture.get_type_document_display().lower()} N°{facture.numero} "
        f"s'élève à {ttc} {symbole} TTC."
    )
    if facture.type_document == 'facture' and facture.total_paye > 0 and facture.solde_restant > 0:
        texte += f" Reste à payer : {formater_montant(facture.solde_restant, facture.decimales)} {symbole}."
    if facture.type_document == 'devis' and facture.date_validite:
        texte += f" Valable jusqu'au {facture.date_validite.strftime('%d/%m/%Y')}."
    texte += "\n" + ("Le document PDF est joint à ce message." if pdf_joint
                     else "Je vous transmets le document PDF par ailleurs.")
    texte += f"\n\nCordialement,\n{params.responsable or params.nom_entreprise}"
    return texte


def lien_whatsapp(numero, texte):
    return f"https://wa.me/{numero}?text={urllib.parse.quote(texte)}"


MODELE_RAPPEL_PAR_DEFAUT = (
    "Bonjour {client},\n\n"
    "Je vous rappelle notre rendez-vous « {titre} » le {date} à {heure}{adresse}.\n"
    "Merci de me prévenir en cas d'empêchement.\n\n"
    "Cordialement,\n{technicien}"
)


def message_rappel_rdv(rdv, params):
    """Message WhatsApp de rappel envoyé au CLIENT. Modèle personnalisable dans les paramètres ;
    variables inconnues laissées telles quelles (jamais d'erreur à cause d'une faute de frappe)."""
    debut = timezone.localtime(rdv.date_debut)
    valeurs = {
        "client": rdv.client.prenom or rdv.client.nom,
        "titre": rdv.titre,
        "date": debut.strftime("%d/%m/%Y"),
        "heure": debut.strftime("%H:%M"),
        "adresse": f" ({rdv.adresse_intervention})" if rdv.adresse_intervention else "",
        "technicien": rdv.technicien.nom_complet if hasattr(rdv.technicien, "nom_complet") else str(rdv.technicien),
        "entreprise": params.nom_entreprise,
    }
    texte = (params.modele_rappel_client or "").strip() or MODELE_RAPPEL_PAR_DEFAUT
    for cle, val in valeurs.items():
        texte = texte.replace("{" + cle + "}", val)
    return texte


def creer_avoir(facture):
    """Avoir (note de crédit) en brouillon, copie des lignes de la facture : on retire ensuite les lignes
    ou on baisse les quantités pour un avoir partiel. La facture d'origine n'est jamais modifiée."""
    if not facture.peut_creer_avoir:
        raise ValidationError("Un avoir ne peut être créé que sur une facture émise ou payée.")
    with transaction.atomic():
        avoir = DevisFacture.objects.create(
            type_document='avoir', rendez_vous=facture.rendez_vous, client=facture.client,
            technicien=facture.technicien, document_origine=facture,
            description_travaux=f"Avoir sur la facture {facture.numero}",
            remise_pourcent=facture.remise_pourcent, taux_tva_applique=facture.taux_tva_applique,
            statut='brouillon',
        )
        _copier_lignes(facture, avoir)
    return avoir


def emettre_avoir(avoir):
    """Émet l'avoir (numéro définitif) après contrôle, puis met la facture d'origine à jour."""
    if avoir.type_document != 'avoir' or avoir.statut != 'brouillon':
        raise ValidationError("Seul un avoir en brouillon peut être émis.")
    facture = avoir.document_origine
    if facture is None or not facture.peut_creer_avoir:
        raise ValidationError("La facture d'origine n'accepte plus d'avoir.")
    if avoir.montant_ttc <= 0:
        raise ValidationError("L'avoir est vide : ajoutez au moins une ligne.")
    creditable = facture.montant_ttc - facture.total_avoirs
    if avoir.montant_ttc > creditable:
        raise ValidationError(
            f"L'avoir ({formater_montant(avoir.montant_ttc, avoir.decimales)}) dépasse le montant restant "
            f"à créditer sur la facture ({formater_montant(creditable, facture.decimales)}).")
    with transaction.atomic():
        avoir.statut = 'emise'
        avoir.date_emission = timezone.localdate()
        avoir.save()
        facture = DevisFacture.objects.get(pk=facture.pk)
        if facture.statut in DevisFacture.STATUTS_A_ENCAISSER and facture.solde_restant == 0:
            # tout est couvert par l'avoir (et les paiements éventuels)
            facture.statut = 'payee' if facture.total_paye > 0 else 'annulee'
            facture.save()
    return avoir
