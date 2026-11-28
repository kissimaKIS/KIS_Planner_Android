"""
TechPlanner - Modèles de données
Interconnexion : User → ProfilTechnicien → RendezVous → DevisFacture → Livraison
"""

import time
from datetime import date, datetime, timedelta

from django.db import models, transaction
from django.contrib.auth.models import User
from django.utils import timezone
from django.core.validators import MaxValueValidator, MinValueValidator
from decimal import Decimal
from django.core.exceptions import ValidationError

from .formats import arrondir

_CACHE_PARAMS = {"t": 0.0, "valeurs": None}
_DEFAUTS_PARAMS = {"decimales": 0, "validite_devis_jours": 30, "livraisons_actives": True, "code_pin_hash": ""}


def _en_date(valeur):
    """date, datetime ou 'AAAA-MM-JJ...' -> date (les vues peuvent passer une chaîne brute)."""
    if isinstance(valeur, datetime):
        return timezone.localtime(valeur).date() if timezone.is_aware(valeur) else valeur.date()
    if isinstance(valeur, date):
        return valeur
    if isinstance(valeur, str) and len(valeur) >= 10:
        try:
            return date.fromisoformat(valeur[:10])
        except ValueError:
            pass
    return timezone.localdate()

# ─────────────────────────────────────────────
# PARAMÈTRES DE L'ENTREPRISE (Singleton)
# ─────────────────────────────────────────────
class ParametresEntreprise(models.Model):
    """
    Modèle Singleton — un seul enregistrement dans la table.
    Contient toutes les infos de l'entreprise + paramètres fiscaux.
    """
    nom_entreprise = models.CharField(max_length=200, verbose_name="Nom de l'entreprise")
    activite = models.CharField(max_length=200, verbose_name="Activité / Secteur", blank=True)
    responsable = models.CharField(max_length=100, verbose_name="Nom du responsable", blank=True)
    adresse = models.TextField(verbose_name="Adresse complète", blank=True)
    telephone = models.CharField(max_length=20, verbose_name="Téléphone", blank=True)
    email = models.EmailField(verbose_name="Email", blank=True)
    site_web = models.URLField(verbose_name="Site web", blank=True)
    siret = models.CharField(max_length=30, verbose_name="NIF / RCCM / N° d'enregistrement", blank=True)
    modele_rappel_client = models.TextField(
        blank=True, verbose_name="Modèle du message de rappel client",
        help_text="Variables : {client} {titre} {date} {heure} {adresse} {technicien} {entreprise}")
    code_pin_hash = models.CharField(max_length=200, blank=True, editable=False,
                                     verbose_name="Code PIN (empreinte)")
    logo = models.ImageField(upload_to='logos/', verbose_name="Logo", null=True, blank=True)
    # Copie du logo DANS la base : le fichier image n'est pas dans une sauvegarde SQLite ;
    # sans cette copie, restaurer après une réinstallation perdait le logo.
    logo_donnees = models.BinaryField(null=True, blank=True, editable=False)

    # Paramètres financiers
    devise = models.CharField(
        max_length=10,
        default='XOF',
        verbose_name="Devise",
    )
    symbole_devise = models.CharField(
        max_length=10,
        default='FCFA',
        verbose_name="Symbole de la devise"
    )
    taux_tva = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('18.00'),
        verbose_name="Taux TVA (%)",
        validators=[MinValueValidator(Decimal('0.00'))]
    )
    decimales = models.PositiveSmallIntegerField(
        default=0, verbose_name="Décimales des montants",
        help_text="0 pour le FCFA (pas de centimes), 2 pour l'euro ou le dollar")
    validite_devis_jours = models.PositiveSmallIntegerField(
        default=30, verbose_name="Validité d'un devis (jours)")
    livraisons_actives = models.BooleanField(
        default=True, verbose_name="Créer une livraison quand une facture est payée")
    mentions_legales = models.TextField(
        verbose_name="Mentions légales / pied de facture",
        blank=True,
        default="Merci pour votre confiance."
    )

    # Rappels (lus aussi directement par le code Android : ne pas renommer sans adapter RappelScheduler.kt)
    rappel_veille = models.BooleanField(
        default=True, verbose_name="Rappel la veille à 18 h")
    rappel_avant_1 = models.PositiveSmallIntegerField(
        default=60, verbose_name="1er rappel avant le RDV (minutes, 0 = aucun)")
    rappel_avant_2 = models.PositiveSmallIntegerField(
        default=15, verbose_name="2e rappel avant le RDV (minutes, 0 = aucun)")
    rappel_recap_heure = models.CharField(
        max_length=5, blank=True, default="07:30",
        verbose_name="Récapitulatif du matin (HH:MM, vide = aucun)")

    class Meta:
        verbose_name = "Paramètres entreprise"
        verbose_name_plural = "Paramètres entreprise"

    def __str__(self):
        return self.nom_entreprise

    def save(self, *args, **kwargs):
        # Forcer le Singleton : on ne garde qu'un seul enregistrement
        self.pk = 1
        self._memoriser_logo()
        super().save(*args, **kwargs)
        self.vider_cache()

    def _memoriser_logo(self):
        """Copie le fichier du logo dans la base (voir logo_donnees).
        Ne ferme jamais un fichier qui vient d'être téléversé : Django doit encore l'enregistrer."""
        try:
            if self.logo:
                if not self.logo._committed:           # nouveau fichier téléversé
                    f = self.logo.file
                    f.seek(0)
                    self.logo_donnees = f.read()
                    f.seek(0)
                else:                                   # fichier déjà enregistré sur le disque
                    with self.logo.storage.open(self.logo.name, "rb") as f:
                        self.logo_donnees = f.read()
            elif self.logo_donnees:
                self.logo_donnees = None
        except (OSError, ValueError):
            pass  # fichier absent : on garde la copie déjà en base

    @classmethod
    def synchroniser_logo(cls):
        """À appeler avant une sauvegarde : met la copie du logo à jour dans la base."""
        p = cls.objects.filter(pk=1).first()
        if p and p.logo:
            p.save()

    @classmethod
    def reparer_logo(cls):
        """À appeler après une restauration : recrée le fichier du logo s'il manque."""
        from django.core.files.base import ContentFile
        p = cls.objects.filter(pk=1).first()
        if not (p and p.logo and p.logo_donnees):
            return False
        try:
            if p.logo.storage.exists(p.logo.name):
                return False
            p.logo.storage.save(p.logo.name, ContentFile(bytes(p.logo_donnees)))
            return True
        except OSError:
            return False

    @classmethod
    def valeurs_courantes(cls):
        """Réglages lus très souvent (décimales...) : mis en cache 5 s pour ne pas interroger
        la base à chaque montant affiché. Toute sauvegarde des paramètres vide le cache."""
        if _CACHE_PARAMS["valeurs"] is None or time.monotonic() - _CACHE_PARAMS["t"] > 5:
            try:
                ligne = cls.objects.filter(pk=1).values(*_DEFAUTS_PARAMS).first()
            except Exception:
                ligne = None
            _CACHE_PARAMS["valeurs"] = ligne or dict(_DEFAUTS_PARAMS)
            _CACHE_PARAMS["t"] = time.monotonic()
        return _CACHE_PARAMS["valeurs"]

    @classmethod
    def vider_cache(cls):
        _CACHE_PARAMS["valeurs"] = None

    @classmethod
    def get_instance(cls):
        """Récupère ou crée l'instance unique des paramètres."""
        obj, _ = cls.objects.get_or_create(
            pk=1,
            defaults={'nom_entreprise': 'Mon Entreprise'}
        )
        return obj


# ─────────────────────────────────────────────
# PROFIL TECHNICIEN
# ─────────────────────────────────────────────
class ProfilTechnicien(models.Model):
    """Fiche technique des techniciens (gérés par le gérant)."""
    nom = models.CharField(max_length=100, verbose_name="Nom")
    prenom = models.CharField(max_length=100, verbose_name="Prénom", blank=True)
    telephone = models.CharField(max_length=20, blank=True, verbose_name="Téléphone")
    specialite = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Spécialité",
        help_text="Ex : Électricité, Plomberie, Design graphique"
    )
    couleur_agenda = models.CharField(
        max_length=7,
        default='#3B82F6',
        verbose_name="Couleur agenda",
        help_text="Code hexadécimal pour l'affichage du calendrier"
    )
    actif = models.BooleanField(default=True, verbose_name="Actif")

    class Meta:
        verbose_name = "Profil Technicien"
        verbose_name_plural = "Profils Techniciens"

    def __str__(self):
        return f"{self.prenom} {self.nom}".strip()

    @property
    def nom_complet(self):
        return f"{self.prenom} {self.nom}".strip()

    @property
    def numero_whatsapp(self):
        """Retourne le numéro WhatsApp nettoyé (avec indicatif 223 si 8 chiffres)."""
        if not self.telephone: return ""
        digits = ''.join(filter(str.isdigit, self.telephone))
        if len(digits) == 8:
            return f"223{digits}"
        return digits


# ─────────────────────────────────────────────
# CLIENT
# ─────────────────────────────────────────────
class Client(models.Model):
    """Fiche client créée par le Gérant."""
    nom = models.CharField(max_length=100, verbose_name="Nom")
    prenom = models.CharField(max_length=100, blank=True, verbose_name="Prénom")
    entreprise = models.CharField(max_length=200, blank=True, verbose_name="Entreprise")
    telephone = models.CharField(max_length=20, verbose_name="Téléphone")
    telephone_whatsapp = models.CharField(
        max_length=20,
        blank=True,
        verbose_name="Téléphone WhatsApp",
        help_text="Format international sans +, ex : 22376413630"
    )
    email = models.EmailField(blank=True, verbose_name="Email")
    adresse = models.TextField(blank=True, verbose_name="Adresse")
    ville = models.CharField(max_length=100, blank=True, verbose_name="Ville")
    code_postal = models.CharField(max_length=10, blank=True, verbose_name="Code postal")
    notes = models.TextField(blank=True, verbose_name="Notes internes")
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Client"
        verbose_name_plural = "Clients"
        ordering = ['nom', 'prenom']

        indexes = [
            models.Index(fields=['nom']),
            models.Index(fields=['telephone']),
        ]

    def __str__(self):
        if self.entreprise:
            return f"{self.nom} {self.prenom} ({self.entreprise})"
        return f"{self.nom} {self.prenom}".strip()

    @property
    def nom_complet(self):
        return f"{self.nom} {self.prenom}".strip()

    @property
    def numero_whatsapp(self):
        """Retourne le numéro WhatsApp nettoyé (avec indicatif 223 si 8 chiffres)."""
        num = self.telephone_whatsapp or self.telephone
        if not num: return ""
        digits = ''.join(filter(str.isdigit, num))
        if len(digits) == 8:
            return f"223{digits}"
        return digits


# ─────────────────────────────────────────────
# RENDEZ-VOUS
# ─────────────────────────────────────────────
class RendezVous(models.Model):
    """Rendez-vous assigné à un technicien par le gérant."""

    STATUT_CHOICES = [
        ('planifie', 'Planifié'),
        ('en_cours', 'En cours'),
        ('termine', 'Terminé'),
        ('annule', 'Annulé'),
        ('reporte', 'Reporté'),
    ]

    PRIORITE_CHOICES = [
        ('normale', 'Normale'),
        ('haute', 'Haute'),
        ('urgente', 'Urgente'),
    ]

    technicien = models.ForeignKey(
        ProfilTechnicien,
        on_delete=models.PROTECT,
        related_name='rendez_vous',
        verbose_name="Technicien"
    )
    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name='rendez_vous',
        verbose_name="Client"
    )
    titre = models.CharField(max_length=200, verbose_name="Titre / Objet de l'intervention")
    description = models.TextField(blank=True, verbose_name="Description détaillée")
    date_debut = models.DateTimeField(verbose_name="Date et heure de début")
    date_fin = models.DateTimeField(verbose_name="Date et heure de fin", null=True, blank=True)
    adresse_intervention = models.TextField(
        blank=True,
        verbose_name="Adresse d'intervention",
        help_text="Laisser vide pour utiliser l'adresse du client"
    )
    statut = models.CharField(
        max_length=20,
        choices=STATUT_CHOICES,
        default='planifie',
        verbose_name="Statut"
    )
    priorite = models.CharField(
        max_length=20,
        choices=PRIORITE_CHOICES,
        default='normale',
        verbose_name="Priorité"
    )
    notes_technicien = models.TextField(
        blank=True,
        verbose_name="Notes du technicien",
        help_text="Remplies à la clôture du RDV"
    )
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)
    termine_le = models.DateTimeField(null=True, blank=True, verbose_name="Terminé le")

    # Un RDV reporté reste à honorer : il doit être rappelé et compté « en attente ».
    STATUTS_ACTIFS = ['planifie', 'en_cours', 'reporte']

    class Meta:
        verbose_name = "Rendez-vous"
        verbose_name_plural = "Rendez-vous"
        ordering = ['date_debut']

        indexes = [
            models.Index(fields=['date_debut']),
            models.Index(fields=['statut']),
            models.Index(fields=['technicien']),
        ]

    def __str__(self):
        return f"[{self.date_debut.strftime('%d/%m %H:%M')}] {self.titre} — {self.client}"

    @property
    def adresse_effective(self):
        """Retourne l'adresse d'intervention ou l'adresse du client si vide."""
        return self.adresse_intervention or self.client.adresse

    @property
    def facture_associee(self):
        """Retourne la facture associée si elle existe."""
        return self.factures.filter(type_document='facture').first()

    @property
    def peut_facturer(self):
        """Un RDV terminé sans facture peut être facturé."""
        return self.statut == 'termine' and not self.factures.filter(type_document='facture').exists()

    def clean(self):
        if self.date_fin and self.date_fin < self.date_debut:
            raise ValidationError(
                "La date de fin doit être postérieure à la date de début."
            )
# ─────────────────────────────────────────────
# DEVIS / FACTURE
# ─────────────────────────────────────────────
class DevisFacture(models.Model):
    """Devis ou facture : lignes de prestations, remise, TVA, paiements (acomptes compris)."""

    TYPE_CHOICES = [
        ('devis', 'Devis'),
        ('facture', 'Facture'),
        ('avoir', 'Avoir'),
    ]

    STATUT_DEVIS = [
        ('brouillon', 'Brouillon'),
        ('envoye', 'Envoyé'),
        ('accepte', 'Accepté'),
        ('refuse', 'Refusé'),
        ('expire', 'Expiré'),
    ]

    STATUT_FACTURE = [
        ('brouillon', 'Brouillon'),
        ('emise', 'Émise'),
        ('partielle', 'Partiellement payée'),
        ('payee', 'Payée'),
        ('en_retard', 'En retard'),
        ('annulee', 'Annulée'),
    ]

    STATUT_CHOICES = [
        ('brouillon', 'Brouillon'),
        ('envoye', 'Envoyé'),
        ('accepte', 'Accepté'),
        ('refuse', 'Refusé'),
        ('expire', 'Expiré'),
        ('emise', 'Émise'),
        ('partielle', 'Partiellement payée'),
        ('payee', 'Payée'),
        ('en_retard', 'En retard'),
        ('annulee', 'Annulée'),
    ]

    # Une facture à encaisser : émise, partiellement payée ou en retard.
    STATUTS_A_ENCAISSER = ['emise', 'partielle', 'en_retard']

    MOYEN_PAIEMENT = [
        ('especes', 'Espèces'),
        ('cheque', 'Chèque'),
        ('virement', 'Virement bancaire'),
        ('carte', 'Carte bancaire'),
        ('mobile', 'Paiement mobile'),
        ('autre', 'Autre'),
    ]

    type_document = models.CharField(
        max_length=10,
        choices=TYPE_CHOICES,
        default='facture',
        verbose_name="Type"
    )
    numero = models.CharField(
        max_length=30,
        unique=True,
        verbose_name="Numéro",
        help_text="Généré automatiquement"
    )
    rendez_vous = models.ForeignKey(
        RendezVous,
        on_delete=models.PROTECT,
        related_name='factures',
        verbose_name="Rendez-vous",
        null=True,
        blank=True
    )
    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name='factures',
        verbose_name="Client"
    )
    technicien = models.ForeignKey(
        ProfilTechnicien,
        on_delete=models.PROTECT,
        related_name='factures',
        verbose_name="Technicien"
    )
    document_origine = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='documents_derives',
        verbose_name="Document d'origine",
        help_text="Le devis dont cette facture est issue"
    )
    description_travaux = models.TextField(
        blank=True,
        verbose_name="Observations"
    )
    montant_ht = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Montant HT (après remise)",
        validators=[MinValueValidator(Decimal('0.00'))]
    )
    remise_pourcent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Remise (%)",
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('100.00'))]
    )
    taux_tva_applique = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('18.00'),
        verbose_name="Taux TVA appliqué (%)",
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('100.00'))]
    )
    statut = models.CharField(
        max_length=20,
        choices=STATUT_CHOICES,
        default='brouillon',
        verbose_name="Statut"
    )
    moyen_paiement = models.CharField(
        max_length=20,
        choices=MOYEN_PAIEMENT,
        blank=True,
        verbose_name="Moyen de paiement"
    )
    notes = models.TextField(blank=True, verbose_name="Notes / Commentaires")
    date_emission = models.DateField(default=timezone.localdate, verbose_name="Date d'émission")
    date_echeance = models.DateField(null=True, blank=True, verbose_name="Date d'échéance")
    date_validite = models.DateField(null=True, blank=True, verbose_name="Valable jusqu'au")
    date_paiement = models.DateField(null=True, blank=True, verbose_name="Date de paiement")
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Devis/Facture"
        verbose_name_plural = "Devis/Factures"
        ordering = ['-date_emission', '-cree_le']

        indexes = [
            models.Index(fields=['numero']),
            models.Index(fields=['statut']),
            models.Index(fields=['date_emission']),
        ]

    def __str__(self):
        return f"{self.get_type_document_display()} {self.numero} — {self.client}"

    # ── Calculs ───────────────────────────────
    @property
    def decimales(self):
        return ParametresEntreprise.valeurs_courantes()["decimales"]

    @property
    def total_lignes_ht(self):
        """Somme des lignes, avant remise."""
        return sum((ligne.total for ligne in self.lignes.all()), Decimal('0'))

    @property
    def montant_remise(self):
        return arrondir(self.total_lignes_ht * self.remise_pourcent / Decimal('100'), self.decimales)

    @property
    def montant_tva(self):
        return arrondir(self.montant_ht * self.taux_tva_applique / Decimal('100'), self.decimales)

    @property
    def montant_ttc(self):
        return arrondir(self.montant_ht, self.decimales) + self.montant_tva

    @property
    def total_paye(self):
        return sum((p.montant for p in self.paiements.all()), Decimal('0'))

    @property
    def avoirs_emis(self):
        """Avoirs émis sur cette facture (un brouillon ou un avoir annulé ne compte pas)."""
        return self.documents_derives.filter(type_document='avoir', statut='emise')

    @property
    def total_avoirs(self):
        return sum((a.montant_ttc for a in self.avoirs_emis), Decimal('0'))

    @property
    def solde_restant(self):
        """Reste à payer : TTC moins les paiements reçus et les avoirs émis."""
        return max(self.montant_ttc - self.total_paye - self.total_avoirs, Decimal('0'))

    @property
    def peut_creer_avoir(self):
        return self.type_document == 'facture' and self.statut in ('emise', 'partielle', 'payee', 'en_retard')

    def recalculer_totaux(self):
        """Recalcule montant_ht (somme des lignes - remise) et l'enregistre."""
        brut = self.total_lignes_ht
        self.montant_ht = arrondir(brut - brut * self.remise_pourcent / Decimal('100'), self.decimales)
        type(self).objects.filter(pk=self.pk).update(montant_ht=self.montant_ht)

    # ── États ─────────────────────────────────
    @property
    def est_modifiable(self):
        """Seul un brouillon se modifie ; une erreur sur un document émis se corrige en le
        dupliquant (le numéro d'un document émis ne doit jamais changer)."""
        return self.statut == 'brouillon'

    @property
    def peut_encaisser(self):
        return self.type_document == 'facture' and self.statut in self.STATUTS_A_ENCAISSER

    @property
    def facture_derivee(self):
        return self.documents_derives.filter(type_document='facture').exclude(statut='annulee').first()

    @property
    def peut_convertir(self):
        return self.type_document == 'devis' and self.statut == 'accepte' and self.facture_derivee is None

    def save(self, *args, **kwargs):
        self.date_emission = _en_date(self.date_emission)
        if self.date_echeance is not None:
            self.date_echeance = _en_date(self.date_echeance)
        if not self.numero:
            self.numero = self._generer_numero()
        if self.type_document == 'devis' and not self.date_validite:
            jours = ParametresEntreprise.valeurs_courantes()["validite_devis_jours"]
            self.date_validite = self.date_emission + timedelta(days=jours)
        super().save(*args, **kwargs)
        # Création automatique d'une livraison si facture payée (réglage activable/désactivable)
        if (self.type_document == 'facture' and self.statut == 'payee'
                and ParametresEntreprise.valeurs_courantes()["livraisons_actives"]):
            self._creer_livraison_si_necessaire()

    def _generer_numero(self):
        """PREFIXE-AAAA-NNNN, sans trou ni doublon : un compteur par type et par année,
        incrémenté dans une transaction."""
        annee = _en_date(self.date_emission).year
        prefixe = {'facture': 'FACT', 'avoir': 'AV'}.get(self.type_document, 'DEVIS')
        with transaction.atomic():
            compteur, _ = CompteurDocument.objects.select_for_update().get_or_create(
                type_document=self.type_document,
                annee=annee,
                defaults={'dernier': self._dernier_numero_existant(prefixe, annee)},
            )
            compteur.dernier += 1
            compteur.save(update_fields=['dernier'])
        return f"{prefixe}-{annee}-{compteur.dernier:04d}"

    @staticmethod
    def _dernier_numero_existant(prefixe, annee):
        """Reprend la numérotation des documents créés avant l'existence du compteur."""
        plus_grand = 0
        for numero in DevisFacture.objects.filter(
            numero__startswith=f"{prefixe}-{annee}-"
        ).values_list('numero', flat=True):
            try:
                plus_grand = max(plus_grand, int(numero.rsplit('-', 1)[-1]))
            except ValueError:
                continue
        return plus_grand

    def _creer_livraison_si_necessaire(self):
        """Crée automatiquement une livraison si la facture passe en 'Payée'."""
        if not hasattr(self, 'livraison'):
            Livraison.objects.get_or_create(
                facture=self,
                defaults={
                    'client': self.client,
                    'technicien': self.technicien,
                    'statut': 'a_preparer',
                    'notes': f"Livraison suite à la facture {self.numero}",
                }
            )


class CompteurDocument(models.Model):
    """Dernier numéro attribué, par type de document et par année."""
    type_document = models.CharField(max_length=10)
    annee = models.PositiveSmallIntegerField()
    dernier = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = [('type_document', 'annee')]


class LigneDocument(models.Model):
    """Une ligne de prestation ou de fourniture d'un devis/facture."""
    document = models.ForeignKey(DevisFacture, on_delete=models.CASCADE, related_name='lignes')
    ordre = models.PositiveSmallIntegerField(default=0)
    designation = models.CharField(max_length=300, verbose_name="Désignation")
    quantite = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('1.00'))
    prix_unitaire = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'),
                                        verbose_name="Prix unitaire HT")

    class Meta:
        ordering = ['ordre', 'id']

    @property
    def total(self):
        return self.quantite * self.prix_unitaire

    def __str__(self):
        return f"{self.designation} × {self.quantite}"


class Paiement(models.Model):
    """Un versement reçu sur une facture (acompte, solde...)."""
    facture = models.ForeignKey(DevisFacture, on_delete=models.PROTECT, related_name='paiements')
    montant = models.DecimalField(max_digits=14, decimal_places=2,
                                  validators=[MinValueValidator(Decimal('0.01'))])
    date = models.DateField(default=timezone.localdate)
    moyen = models.CharField(max_length=20, choices=DevisFacture.MOYEN_PAIEMENT, blank=True)
    note = models.CharField(max_length=200, blank=True)
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['date', 'id']

    def __str__(self):
        return f"{self.montant} le {self.date} ({self.facture.numero})"


# ─────────────────────────────────────────────
# LIVRAISON
# ─────────────────────────────────────────────
class Livraison(models.Model):
    """Suivi logistique créé automatiquement lors du paiement d'une facture."""

    STATUT_CHOICES = [
        ('a_preparer', 'À préparer'),
        ('en_cours', 'En cours'),
        ('livre', 'Livré'),
        ('probleme', 'Problème signalé'),
    ]

    facture = models.OneToOneField(
        DevisFacture,
        on_delete=models.PROTECT,
        related_name='livraison',
        verbose_name="Facture associée"
    )
    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name='livraisons',
        verbose_name="Client"
    )
    technicien = models.ForeignKey(
        ProfilTechnicien,
        on_delete=models.PROTECT,
        related_name='livraisons',
        verbose_name="Technicien assigné"
    )
    statut = models.CharField(
        max_length=20,
        choices=STATUT_CHOICES,
        default='a_preparer',
        verbose_name="Statut"
    )
    adresse_livraison = models.TextField(
        blank=True,
        verbose_name="Adresse de livraison",
        help_text="Laisser vide pour utiliser l'adresse du client"
    )
    notes = models.TextField(blank=True, verbose_name="Notes logistique")
    date_prevue = models.DateField(null=True, blank=True, verbose_name="Date prévue")
    date_livraison_effective = models.DateField(
        null=True,
        blank=True,
        verbose_name="Date de livraison effective"
    )
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Livraison"
        verbose_name_plural = "Livraisons"
        ordering = ['-cree_le']

    def __str__(self):
        return f"Livraison #{self.pk} — {self.client} ({self.get_statut_display()})"

    @property
    def adresse_effective(self):
        return self.adresse_livraison or self.client.adresse
