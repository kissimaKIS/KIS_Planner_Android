"""Régression : restaurer remplaçait la table des sessions -> SessionInterrupted -> « Bad Request (400) ».
Ne peut pas se tester avec la base en mémoire : on lance un vrai serveur sur une base fichier."""
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
PYTHON_DIR = RACINE / "app" / "src" / "main" / "python"


def test_restauration_ne_renvoie_pas_400(tmp_path):
    r = subprocess.run([sys.executable, str(RACINE / "tests" / "e2e_restauration.py"), str(tmp_path)],
                       cwd=PYTHON_DIR, capture_output=True, text=True, timeout=120)
    sortie = r.stdout + r.stderr
    assert "restaurer 302 /dashboard/" in sortie, sortie[-1500:]
    assert "suite 200" in sortie
