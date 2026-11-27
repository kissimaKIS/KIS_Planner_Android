"""
OBSOLÈTE depuis la version 1.1.0 : KIS Planner n'accepte plus que les clés v4 signées Ed25519 par le
portail KIS. Les clés produites par ce script (SHA-256 + secret partagé) sont refusées par l'application.
Garder ce fichier uniquement pour mémoire.
"""
raise SystemExit("Générateur obsolète : utilisez le portail KIS pour émettre une clé v4.")

import hashlib
from datetime import datetime, timedelta

# DOIT ÊTRE IDENTIQUE AU SERVEUR ET AU CLIENT
SECRET = "KIS_SECRET_2026"

def generate_signature(machine, days, expiry_str):
    """Calcule la signature SHA-256."""
    raw = machine + SECRET + str(days) + expiry_str
    sig = hashlib.sha256(raw.encode()).hexdigest()
    return sig[:8].upper()

def main():
    print("="*45)
    print("   GENERATEUR DE CLES KIS PLANNER (ANDROID)")
    print("="*45)

    print("\n[!] Important : Demandez au client l'ID affiché sur son")
    print("    téléphone (ex: CUV-88AFB2 ou l'ID complet).")

    mid = input("\nEntrez l'ID Appareil (ou ANDROID_ID complet) : ").strip()
    if not mid:
        print("Erreur : ID manquant.")
        return

    print("\nTypes d'abonnements :")
    print(" 1. 30 Jours")
    print(" 2. 90 Jours")
    print(" 3. 180 Jours")
    print(" 4. 365 Jours")
    print(" 5. Permanent (99999 jours)")

    choice = input("\nChoisissez une option (1-5) : ")
    days_map = {'1': 30, '2': 90, '3': 180, '4': 365, '5': 99999}
    days = days_map.get(choice, 30)

    # Pour le calcul de la date d'expiration
    if days == 99999:
        expiry_date = datetime.strptime("20991231", "%Y%m%d")
    else:
        expiry_date = datetime.now() + timedelta(days=days)

    expiry_str = expiry_date.strftime("%Y%m%d")

    # Calcul de la signature basé sur l'ID Machine REEL (transmis au serveur)
    # Note : Si l'utilisateur a entré un ID court type CUV-XXXX,
    # cela ne marchera pas si le client utilise l'ID long en interne.
    # SUR ANDROID : Nous utilisons l'ID Android complet pour la signature.

    sig = generate_signature(mid, days, expiry_str)

    # Format KIS-XXXX-XXXX-DAYS-YYYYMMDD
    key = f"KIS-{sig[:4]}-{sig[4:]}-{days}-{expiry_str}"

    print("\n" + "─"*45)
    print(f"CLE A ENVOYER AU CLIENT :")
    print(f"\033[1m{key}\033[0m")
    print("─"*45)
    print(f"Expiration : {expiry_date.strftime('%d/%m/%Y')}")
    print("="*45)

if __name__ == "__main__":
    main()
