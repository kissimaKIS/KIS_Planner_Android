"""
TechPlanner - Configuration de l'administration Django
"""

from django.contrib import admin
from .models import (
    ParametresEntreprise, ProfilTechnicien,
    Client, RendezVous, DevisFacture, Livraison
)


@admin.register(ParametresEntreprise)
class ParametresEntrepriseAdmin(admin.ModelAdmin):
    list_display = ['nom_entreprise', 'responsable', 'telephone', 'devise', 'taux_tva']
    fieldsets = (
        ('Identité', {'fields': ('nom_entreprise', 'activite', 'responsable', 'logo')}),
        ('Coordonnées', {'fields': ('adresse', 'telephone', 'email', 'site_web', 'siret')}),
        ('Paramètres financiers', {'fields': ('devise', 'symbole_devise', 'taux_tva')}),
        ('Documents', {'fields': ('mentions_legales',)}),
    )


@admin.register(ProfilTechnicien)
class ProfilTechnicienAdmin(admin.ModelAdmin):
    list_display = ['nom', 'prenom', 'specialite', 'telephone', 'actif']
    list_filter = ['actif']
    search_fields = ['nom', 'prenom', 'telephone']


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ['nom', 'prenom', 'entreprise', 'telephone', 'ville', 'cree_le']
    search_fields = ['nom', 'prenom', 'entreprise', 'telephone']
    list_filter = ['ville']


@admin.register(RendezVous)
class RendezVousAdmin(admin.ModelAdmin):
    list_display = ['titre', 'technicien', 'client', 'date_debut', 'statut', 'priorite']
    list_filter = ['statut', 'priorite', 'date_debut']
    search_fields = ['titre', 'client__nom', 'technicien__nom']
    date_hierarchy = 'date_debut'


@admin.register(DevisFacture)
class DevisFactureAdmin(admin.ModelAdmin):
    list_display = ['numero', 'type_document', 'client', 'technicien', 'montant_ht', 'montant_ttc', 'statut', 'date_emission']
    list_filter = ['type_document', 'statut', 'date_emission']
    search_fields = ['numero', 'client__nom']
    readonly_fields = ['numero', 'montant_tva', 'montant_ttc']

    def montant_ttc(self, obj):
        return obj.montant_ttc
    montant_ttc.short_description = 'Montant TTC'

    def montant_tva(self, obj):
        return obj.montant_tva
    montant_tva.short_description = 'Montant TVA'


@admin.register(Livraison)
class LivraisonAdmin(admin.ModelAdmin):
    list_display = ['pk', 'client', 'technicien', 'statut', 'date_prevue', 'date_livraison_effective']
    list_filter = ['statut']
    search_fields = ['client__nom', 'facture__numero']
