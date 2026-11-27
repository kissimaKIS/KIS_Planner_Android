"""TechPlanner - Formulaires et lecture des lignes de devis/facture."""

from decimal import Decimal, InvalidOperation
from itertools import zip_longest

from django import forms

from .models import DevisFacture

LIMITE = Decimal('100000000000')  # 10^11 : au-delà, le champ de la base déborderait


class DocumentForm(forms.ModelForm):
    """En-tête d'un devis/facture. Les lignes, le statut et le paiement sont gérés à part."""

    class Meta:
        model = DevisFacture
        fields = [
            'type_document', 'client', 'technicien', 'taux_tva_applique', 'remise_pourcent',
            'date_emission', 'date_echeance', 'date_validite', 'notes', 'description_travaux',
        ]


def _decimal(brut, defaut):
    brut = (brut or '').strip().replace(' ', '').replace(' ', '').replace(',', '.')
    if not brut:
        return Decimal(defaut)
    return Decimal(brut)


def lire_lignes(post):
    """Lit ligne_designation[] / ligne_quantite[] / ligne_prix[].
    Retourne (lignes, erreurs) ; les lignes entièrement vides sont ignorées."""
    lignes, erreurs = [], []
    ensemble = zip_longest(
        post.getlist('ligne_designation'), post.getlist('ligne_quantite'), post.getlist('ligne_prix'),
        fillvalue='',
    )
    for numero, (designation, quantite, prix) in enumerate(ensemble, start=1):
        designation = (designation or '').strip()
        if not designation and not (quantite or '').strip() and not (prix or '').strip():
            continue
        if not designation:
            erreurs.append(f"Ligne {numero} : la désignation est obligatoire.")
            continue
        try:
            q = _decimal(quantite, '1')
            p = _decimal(prix, '0')
        except InvalidOperation:
            erreurs.append(f"Ligne {numero} : quantité ou prix invalide.")
            continue
        if q <= 0:
            erreurs.append(f"Ligne {numero} : la quantité doit être positive.")
        elif p < 0:
            erreurs.append(f"Ligne {numero} : le prix ne peut pas être négatif.")
        elif q >= LIMITE or p >= LIMITE:
            erreurs.append(f"Ligne {numero} : montant trop grand.")
        else:
            lignes.append({
                'designation': designation[:300],
                'quantite': q.quantize(Decimal('0.01')),
                'prix_unitaire': p.quantize(Decimal('0.01')),
            })
    if not lignes and not erreurs:
        erreurs.append("Ajoutez au moins une ligne de prestation.")
    return lignes, erreurs
