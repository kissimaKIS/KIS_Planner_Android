"""
TechPlanner - Génération PDF avec ReportLab
Produit des factures/devis professionnels en Pure Python.
"""

import io
from decimal import Decimal
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_RIGHT, TA_CENTER
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer,
    Table, TableStyle, HRFlowable, Image
)
from reportlab.pdfgen import canvas


# ── Palette de couleurs ───────────────────────
COULEUR_PRIMAIRE   = colors.HexColor('#1e293b')   # Slate 800
COULEUR_ACCENT     = colors.HexColor('#3b82f6')   # Blue 500
COULEUR_ACCENT_2   = colors.HexColor('#0f172a')   # Slate 900
COULEUR_FOND_TABLE = colors.HexColor('#f1f5f9')   # Slate 100
COULEUR_VERT       = colors.HexColor('#16a34a')   # Green 600
COULEUR_GRIS_CLAIR = colors.HexColor('#94a3b8')   # Slate 400
BLANC              = colors.white
NOIR               = colors.black


from .formats import formater_montant  # noqa: E402
from xml.sax.saxutils import escape as _esc  # noqa: E402


def generer_pdf_facture(facture, params):
    """
    Génère un PDF de facture/devis professionnel.
    
    Args:
        facture: instance DevisFacture
        params: instance ParametresEntreprise
    
    Returns:
        io.BytesIO — buffer contenant le PDF
    """
    buffer = io.BytesIO()
    largeur, hauteur = A4  # 210 x 297 mm

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=15*mm,
        leftMargin=15*mm,
        topMargin=15*mm,
        bottomMargin=20*mm,
        title=f"{facture.get_type_document_display()} {facture.numero}",
        author=params.nom_entreprise,
    )

    styles = getSampleStyleSheet()
    elements = []

    # ── Styles personnalisés ─────────────────
    style_titre_doc = ParagraphStyle(
        'TitreDoc',
        fontSize=32,
        textColor=COULEUR_ACCENT,
        fontName='Helvetica-Bold',
        alignment=TA_RIGHT,
        spaceAfter=10*mm,
    )
    style_numero = ParagraphStyle(
        'Numero',
        fontSize=11,
        textColor=COULEUR_GRIS_CLAIR,
        fontName='Helvetica',
        alignment=TA_RIGHT,
        spaceAfter=1*mm,
    )
    style_nom_entreprise = ParagraphStyle(
        'NomEntreprise',
        fontSize=16,
        textColor=COULEUR_PRIMAIRE,
        fontName='Helvetica-Bold',
        alignment=TA_LEFT,
    )
    style_normal = ParagraphStyle(
        'Normal2',
        fontSize=9,
        textColor=COULEUR_PRIMAIRE,
        fontName='Helvetica',
        leading=14,
    )
    style_small = ParagraphStyle(
        'Small',
        fontSize=8,
        textColor=COULEUR_GRIS_CLAIR,
        fontName='Helvetica',
        leading=12,
    )
    style_label = ParagraphStyle(
        'Label',
        fontSize=8,
        textColor=COULEUR_GRIS_CLAIR,
        fontName='Helvetica-Bold',
        spaceAfter=1*mm,
    )
    style_cell_header = ParagraphStyle(
        'CellHeader',
        fontSize=9,
        textColor=BLANC,
        fontName='Helvetica-Bold',
        alignment=TA_CENTER,
    )
    style_cell = ParagraphStyle(
        'Cell',
        fontSize=9,
        textColor=COULEUR_PRIMAIRE,
        fontName='Helvetica',
    )
    style_cell_right = ParagraphStyle(
        'CellRight',
        fontSize=9,
        textColor=COULEUR_PRIMAIRE,
        fontName='Helvetica',
        alignment=TA_RIGHT,
    )
    style_total_label = ParagraphStyle(
        'TotalLabel',
        fontSize=10,
        textColor=COULEUR_PRIMAIRE,
        fontName='Helvetica-Bold',
        alignment=TA_RIGHT,
    )
    style_total_value = ParagraphStyle(
        'TotalValue',
        fontSize=10,
        textColor=COULEUR_PRIMAIRE,
        fontName='Helvetica-Bold',
        alignment=TA_RIGHT,
    )
    style_grand_total_label = ParagraphStyle(
        'GrandTotalLabel',
        fontSize=13,
        textColor=BLANC,
        fontName='Helvetica-Bold',
        alignment=TA_RIGHT,
    )
    style_grand_total_value = ParagraphStyle(
        'GrandTotalValue',
        fontSize=13,
        textColor=BLANC,
        fontName='Helvetica-Bold',
        alignment=TA_RIGHT,
    )
    style_mention = ParagraphStyle(
        'Mention',
        fontSize=8,
        textColor=COULEUR_GRIS_CLAIR,
        fontName='Helvetica-Oblique',
        alignment=TA_CENTER,
    )

    sym = params.symbole_devise
    dec = facture.decimales

    def m(valeur):
        return f"{formater_montant(valeur, dec)} {sym}"

    # ══════════════════════════════════════════
    # EN-TÊTE : Entreprise + Type document
    # ══════════════════════════════════════════
    def formater_adresse(p):
        lignes = []

        if p.adresse:
            lignes.append(p.adresse)

        if p.telephone:
            lignes.append(f"Tél : {p.telephone}")

        if p.email:
            lignes.append(f"Email : {p.email}")

        if p.site_web:
            lignes.append(f"Web : {p.site_web}")

        if p.siret:
            lignes.append(f"NIF / RCCM : {p.siret}")

        return "\n".join(lignes)

    col_gauche = []

    if params.logo:
        try:
            logo = Image(params.logo.path, width=35*mm, height=30*mm)
            col_gauche.append(logo)
            col_gauche.append(Spacer(1, 2*mm))
        except Exception as e:
            print("Erreur logo PDF :", e)

    col_gauche.append(
        Paragraph(params.nom_entreprise, style_nom_entreprise)
    )
    col_gauche.append(Spacer(1, 2*mm))
    if params.activite:
        col_gauche.append(Paragraph(params.activite, style_small))
        col_gauche.append(Spacer(1, 1*mm))

    adresse_txt = formater_adresse(params)
    for ligne in adresse_txt.split('\n'):
        if ligne.strip():
            col_gauche.append(Paragraph(ligne, style_normal))

    col_droite = [
        Paragraph(facture.get_type_document_display().upper(), style_titre_doc),

        Spacer(1, 8*mm),

        Paragraph(f"N° {facture.numero}", style_numero),
        Paragraph(f"Date : {facture.date_emission.strftime('%d/%m/%Y')}", style_numero),
    ]
    if facture.type_document == 'avoir' and facture.document_origine:
        col_droite.append(Paragraph(f"Avoir sur la facture {facture.document_origine.numero}", style_numero))
    if facture.type_document == 'devis' and facture.date_validite:
        col_droite.append(Paragraph(f"Valable jusqu'au : {facture.date_validite.strftime('%d/%m/%Y')}", style_numero))
    if facture.date_echeance:
        col_droite.append(Paragraph(f"Échéance : {facture.date_echeance.strftime('%d/%m/%Y')}", style_numero))

    entete_data = [[col_gauche, col_droite]]
    entete_table = Table(entete_data, colWidths=[120*mm, 60*mm])
    entete_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
    ]))
    elements.append(entete_table)
    elements.append(Spacer(1, 5*mm))
    elements.append(HRFlowable(width='100%', thickness=2, color=COULEUR_ACCENT, spaceAfter=5*mm))

    # ══════════════════════════════════════════
    # SECTION : Émetteur + Client côte à côte
    # ══════════════════════════════════════════
    client = facture.client

    def bloc_client():
        lignes = []
        nom_affiche = client.entreprise if client.entreprise else client.nom_complet
        lignes.append(Paragraph(nom_affiche, ParagraphStyle('cn', fontSize=11, fontName='Helvetica-Bold', textColor=COULEUR_PRIMAIRE)))
        if client.entreprise and client.nom_complet:
            lignes.append(Paragraph(f"À l'attention de : {client.nom_complet}", style_small))
        for l in [client.adresse, f"{getattr(client,'code_postal','')} {getattr(client,'ville','')}".strip(), client.telephone, client.email]:
            if l and l.strip():
                lignes.append(Paragraph(l, style_normal))
        return lignes

    bloc_emetteur = [
        Paragraph("ÉMETTEUR", style_label),
        Paragraph(
            params.responsable or params.nom_entreprise,
            ParagraphStyle(
                'e',
                fontSize=10,
                fontName='Helvetica-Bold',
                textColor=COULEUR_PRIMAIRE
            )
        ),
    ]

    if params.adresse:
        bloc_emetteur.append(
            Paragraph(params.adresse, style_normal)
        )

    if params.telephone:
        bloc_emetteur.append(
            Paragraph(f"Tél : {params.telephone}", style_normal)
        )

    if params.email:
        bloc_emetteur.append(
            Paragraph(params.email, style_normal)
        )

    if params.site_web:
        bloc_emetteur.append(
            Paragraph(params.site_web, style_normal)
        )
    bloc_dest = [
        Paragraph("DESTINATAIRE", style_label),
    ] + bloc_client()

    adresses_data = [[bloc_emetteur, '', bloc_dest]]
    adresses_table = Table(adresses_data, colWidths=[85*mm, 10*mm, 85*mm])
    adresses_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 3*mm),
        ('RIGHTPADDING', (0, 0), (-1, -1), 3*mm),
        ('TOPPADDING', (0, 0), (-1, -1), 3*mm),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3*mm),
        ('BOX', (0, 0), (0, 0), 0.5, COULEUR_FOND_TABLE),
        ('BOX', (2, 0), (2, 0), 0.5, COULEUR_ACCENT),
        ('BACKGROUND', (0, 0), (0, 0), COULEUR_FOND_TABLE),
        ('BACKGROUND', (2, 0), (2, 0), colors.HexColor('#eff6ff')),
    ]))
    elements.append(adresses_table)
    elements.append(Spacer(1, 6*mm))

    # ══════════════════════════════════════════
    # TABLEAU DES PRESTATIONS
    # ══════════════════════════════════════════
    avec_tva = facture.taux_tva_applique > 0
    entetes = [
        Paragraph("DÉSIGNATION", style_cell_header),
        Paragraph("QTÉ", style_cell_header),
        Paragraph("P.U. HT", style_cell_header),
        Paragraph("TOTAL HT", style_cell_header),
    ]
    lignes_tableau = [entetes]
    for l in facture.lignes.all():
        lignes_tableau.append([
            Paragraph(_esc(l.designation), style_cell),
            Paragraph(f"{l.quantite.normalize():f}", style_cell_right),
            Paragraph(formater_montant(l.prix_unitaire, dec), style_cell_right),
            Paragraph(formater_montant(l.total, dec), style_cell_right),
        ])
    if facture.description_travaux:
        lignes_tableau.append([Paragraph(_esc(facture.description_travaux), style_small), '', '', ''])

    # RDV associé (si existant)
    if facture.rendez_vous:
        rdv = facture.rendez_vous
        rdv_txt = f"Intervention du {rdv.date_debut.strftime('%d/%m/%Y à %H:%M')}"
        if rdv.adresse_effective:
            rdv_txt += f"<br/>{_esc(rdv.adresse_effective)}"
        lignes_tableau.append([
            Paragraph(rdv_txt, style_small),
            '', '', '',
        ])

    col_widths = [96*mm, 16*mm, 32*mm, 36*mm]
    tableau = Table(lignes_tableau, colWidths=col_widths, repeatRows=1)
    tableau.setStyle(TableStyle([
        # En-tête
        ('BACKGROUND', (0, 0), (-1, 0), COULEUR_ACCENT_2),
        ('TEXTCOLOR', (0, 0), (-1, 0), BLANC),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 9),
        ('TOPPADDING', (0, 0), (-1, 0), 4*mm),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 4*mm),
        # Corps
        ('BACKGROUND', (0, 1), (-1, -1), BLANC),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [BLANC, COULEUR_FOND_TABLE]),
        ('TOPPADDING', (0, 1), (-1, -1), 3*mm),
        ('BOTTOMPADDING', (0, 1), (-1, -1), 3*mm),
        ('LEFTPADDING', (0, 0), (-1, -1), 3*mm),
        ('RIGHTPADDING', (0, 0), (-1, -1), 3*mm),
        # Alignement colonnes numériques
        ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        # Bordures
        ('GRID', (0, 0), (-1, -1), 0.3, colors.HexColor('#e2e8f0')),
        ('BOX', (0, 0), (-1, -1), 0.5, COULEUR_ACCENT),
    ]))
    elements.append(tableau)
    elements.append(Spacer(1, 4*mm))

    # ══════════════════════════════════════════
    # TOTAUX
    # ══════════════════════════════════════════
    totaux_data = []
    if facture.remise_pourcent:
        totaux_data.append([
            Paragraph("Total des lignes :", style_total_label), Paragraph(m(facture.total_lignes_ht), style_total_value)])
        totaux_data.append([
            Paragraph(f"Remise ({facture.remise_pourcent.normalize():f} %) :", style_total_label),
            Paragraph("- " + m(facture.montant_remise), style_total_value)])
    totaux_data.append([
        Paragraph("Total HT :" if avec_tva else "Total :", style_total_label), Paragraph(m(facture.montant_ht), style_total_value)])
    if avec_tva:
        totaux_data.append([
            Paragraph(f"TVA ({facture.taux_tva_applique.normalize():f} %) :", style_total_label),
            Paragraph(m(facture.montant_tva), style_total_value)])
    totaux_table = Table(totaux_data, colWidths=[145*mm, 35*mm])
    totaux_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 2*mm),
        ('RIGHTPADDING', (0, 0), (-1, -1), 2*mm),
        ('TOPPADDING', (0, 0), (-1, -1), 1.5*mm),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5*mm),
    ]))
    elements.append(totaux_table)
    elements.append(Spacer(1, 2*mm))

    # Grand total TTC
    grand_total_data = [[
        Paragraph("TOTAL TTC" if avec_tva else "TOTAL À PAYER", style_grand_total_label),
        Paragraph(m(facture.montant_ttc), style_grand_total_value),
    ]]
    gt_table = Table(grand_total_data, colWidths=[145*mm, 35*mm])
    gt_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), COULEUR_ACCENT),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 4*mm),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4*mm),
        ('TOPPADDING', (0, 0), (-1, -1), 3*mm),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3*mm),
        ('ROUNDEDCORNERS', [3], ),
    ]))
    elements.append(gt_table)
    elements.append(Spacer(1, 6*mm))

    # ══════════════════════════════════════════
    # INFOS PAIEMENT + STATUT
    # Uniquement pour les FACTURES
    # ══════════════════════════════════════════

    if facture.type_document == 'facture':

        paiements = list(facture.paiements.all())
        avoirs = list(facture.avoirs_emis)
        if paiements or avoirs or facture.statut in ('payee', 'partielle'):
            paiement_lignes = []
            for pay in paiements:
                moyen = f" ({pay.get_moyen_display()})" if pay.moyen else ""
                paiement_lignes.append(Paragraph(f"Paiement du {pay.date.strftime('%d/%m/%Y')}{moyen} : {m(pay.montant)}", style_normal))
            for av in avoirs:
                paiement_lignes.append(Paragraph(f"Avoir {av.numero} : - {m(av.montant_ttc)}", style_normal))
            if avoirs and facture.statut not in ('partielle', 'payee'):
                paiement_lignes.append(Paragraph(f"<b>Reste à payer : {m(facture.solde_restant)}</b>", style_normal))
            if facture.statut == 'partielle':
                paiement_lignes.append(Paragraph(f"<b>Reste à payer : {m(facture.solde_restant)}</b>", style_normal))
            if facture.statut == 'payee':
                paiement_lignes.append(Paragraph("✓ FACTURE ACQUITTÉE", ParagraphStyle('payee', fontSize=11, fontName='Helvetica-Bold', textColor=COULEUR_VERT)))

            if paiement_lignes:
                paiement_data = [[paiement_lignes]]
                paiement_table = Table(paiement_data, colWidths=[180*mm])
                paiement_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, -1), COULEUR_FOND_TABLE),
                    ('BOX', (0, 0), (-1, -1), 0.5, COULEUR_ACCENT),
                    ('LEFTPADDING', (0, 0), (-1, -1), 4*mm),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 4*mm),
                    ('TOPPADDING', (0, 0), (-1, -1), 3*mm),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 3*mm),
                ]))
                elements.append(paiement_table)
                elements.append(Spacer(1, 5*mm))

    # ══════════════════════════════════════════
    # TECHNICIEN
    # ══════════════════════════════════════════
    tech_txt = f"Technicien : {facture.technicien.nom_complet}"
    if facture.technicien.specialite:
        tech_txt += f" — {facture.technicien.specialite}"
    elements.append(Paragraph(tech_txt, style_small))
    elements.append(Spacer(1, 4*mm))

    # ══════════════════════════════════════════
    # MENTIONS LÉGALES (pied de page)
    # ══════════════════════════════════════════
    elements.append(HRFlowable(width='100%', thickness=0.5, color=COULEUR_GRIS_CLAIR, spaceAfter=3*mm))
    if params.mentions_legales:
        elements.append(Paragraph(params.mentions_legales, style_mention))
    
    # ── Construction du PDF ──────────────────
    doc.build(elements)
    buffer.seek(0)
    return buffer
