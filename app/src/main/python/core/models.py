"""
TechPlanner - Modèles de données
Interconnexion : User → ProfilTechnicien → RendezVous → DevisFacture → Livraison
"""

from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from django.core.validators import MinValueValidator
from decimal import Decimal
from django.core.exceptions import ValidationError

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
    siret = models.CharField(max_length=14, verbose_name="N° SIRET", blank=True)
    logo = models.ImageField(upload_to='logos/', verbose_name="Logo", null=True, blank=True)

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
        default=Decimal('20.00'),
        verbose_name="Taux TVA (%)",
        validators=[MinValueValidator(Decimal('0.00'))]
    )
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
        super().save(*args, **kwargs)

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
        help_text="Format international sans +, ex: 33612345678"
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
    """Modèle unifié Devis/Facture avec calcul automatique TTC."""

    TYPE_CHOICES = [
        ('devis', 'Devis'),
        ('facture', 'Facture'),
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
        ('payee', 'Payée'),
        ('en_retard', 'En retard'),
        ('annulee', 'Annulée'),
    ]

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
    description_travaux = models.TextField(
        verbose_name="Description des travaux / prestations"
    )
    montant_ht = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        verbose_name="Montant HT",
        validators=[MinValueValidator(Decimal('0.00'))]
    )
    taux_tva_applique = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('20.00'),
        verbose_name="Taux TVA appliqué (%)"
    )
    statut = models.CharField(
        max_length=20,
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
    date_emission = models.DateField(default=timezone.now, verbose_name="Date d'émission")
    date_echeance = models.DateField(null=True, blank=True, verbose_name="Date d'échéance")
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

    # ── Propriétés de calcul ──────────────────
    @property
    def montant_tva(self):
        """Calcule le montant de la TVA."""
        return (self.montant_ht * self.taux_tva_applique / Decimal('100')).quantize(Decimal('0.01'))

    @property
    def montant_ttc(self):
        """Calcule le montant TTC = HT + TVA."""
        return (self.montant_ht + self.montant_tva).quantize(Decimal('0.01'))

    def save(self, *args, **kwargs):
        # Génération automatique du numéro si vide
        if not self.numero:
            self.numero = self._generer_numero()
        super().save(*args, **kwargs)
        # Création automatique d'une livraison si facture payée
        if self.type_document == 'facture' and self.statut == 'payee':
            self._creer_livraison_si_necessaire()

    def _generer_numero(self):
        from django.utils import timezone

        annee = timezone.now().year
        prefixe = 'FACT' if self.type_document == 'facture' else 'DEVIS'

        dernier = (
            DevisFacture.objects
            .filter(
                type_document=self.type_document,
                date_emission__year=annee
            )
            .order_by('-id')
            .first()
        )

        if dernier:
            try:
                numero = int(dernier.numero.split('-')[-1]) + 1
            except Exception:
                numero = 1
        else:
            numero = 1

        return f"{prefixe}-{annee}-{numero:04d}"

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
