"""Lot 1 : sauvegardes cohérentes, validation, restauration, rétention."""
import sqlite3
import time

import pytest

from core import backup_utils as bu


def faire_base(chemin, nb_clients=1, tables=("core_client", "core_rendezvous", "core_devisfacture")):
    con = sqlite3.connect(chemin)
    for t in tables:
        con.execute(f"CREATE TABLE {t} (id INTEGER PRIMARY KEY, nom TEXT)")
    if "core_client" in tables:
        for i in range(nb_clients):
            con.execute("INSERT INTO core_client (nom) VALUES (?)", (f"c{i}",))
    con.commit()
    con.close()
    return chemin


@pytest.fixture
def racine(tmp_path, monkeypatch):
    r = tmp_path / "backups"
    monkeypatch.setattr(bu, "_racine", lambda: r)
    return r


def test_resoudre_accepte_nom_et_dossier(racine):
    (racine / "manuel").mkdir(parents=True)
    f = racine / "manuel" / "kis_planner_1.sqlite3"
    f.write_bytes(b"x")
    assert bu.resoudre_sauvegarde("manuel/kis_planner_1.sqlite3") == f.resolve()
    assert bu.resoudre_sauvegarde(str(f)) == f.resolve()  # ancien format : chemin complet
    assert bu.resoudre_sauvegarde("kis_planner_1.sqlite3") == f.resolve()


@pytest.mark.parametrize("val", ["", None, "../x.sqlite3", "/etc/passwd", "licence.dat", "a/../../b.sqlite3", "manuel/inconnu.sqlite3"])
def test_resoudre_refuse(racine, val):
    (racine / "manuel").mkdir(parents=True)
    with pytest.raises(bu.SauvegardeInvalide):
        bu.resoudre_sauvegarde(val)


def test_copie_sqlite_coherente(tmp_path):
    src = faire_base(tmp_path / "src.sqlite3", nb_clients=5)
    dst = tmp_path / "copie.sqlite3"
    bu._copier_sqlite(src, dst)
    assert sqlite3.connect(dst).execute("select count(*) from core_client").fetchone()[0] == 5


def test_validation_refuse_fichier_non_sqlite(tmp_path):
    f = tmp_path / "x.sqlite3"
    f.write_bytes(b"ceci n'est pas une base" * 50)
    with pytest.raises(bu.SauvegardeInvalide):
        bu.valider_fichier_sqlite(f)


def test_validation_refuse_base_sans_tables_kis(tmp_path):
    f = faire_base(tmp_path / "x.sqlite3", tables=("autre",))
    with pytest.raises(bu.SauvegardeInvalide):
        bu.valider_fichier_sqlite(f)


def test_validation_accepte_base_valide(tmp_path):
    bu.valider_fichier_sqlite(faire_base(tmp_path / "ok.sqlite3"))


def test_restauration_remplace_et_garde_une_copie_de_securite(tmp_path, racine, monkeypatch):
    live = faire_base(tmp_path / "live.sqlite3", nb_clients=1)
    sauv = faire_base(tmp_path / "sauv.sqlite3", nb_clients=3)
    monkeypatch.setattr(bu, "_chemin_db", lambda: live)
    bu.restaurer_sauvegarde(sauv)
    assert sqlite3.connect(live).execute("select count(*) from core_client").fetchone()[0] == 3
    securite = list((racine / "securite_avant_restauration").glob("*.sqlite3"))
    assert len(securite) == 1
    assert sqlite3.connect(securite[0]).execute("select count(*) from core_client").fetchone()[0] == 1


def test_restauration_refuse_un_fichier_invalide_sans_toucher_la_base(tmp_path, racine, monkeypatch):
    live = faire_base(tmp_path / "live.sqlite3", nb_clients=2)
    mauvais = tmp_path / "mauvais.sqlite3"
    mauvais.write_bytes(b"x" * 500)
    monkeypatch.setattr(bu, "_chemin_db", lambda: live)
    with pytest.raises(bu.SauvegardeInvalide):
        bu.restaurer_sauvegarde(mauvais)
    assert sqlite3.connect(live).execute("select count(*) from core_client").fetchone()[0] == 2


def test_retention_par_dossier(racine):
    for dossier, n in (("auto", 20), ("manuel", 35)):
        d = racine / dossier
        d.mkdir(parents=True)
        for i in range(n):
            f = d / f"kis_planner_{i:03d}.sqlite3"
            f.write_bytes(b"x")
            t = time.time() - (n - i) * 10
            import os
            os.utime(f, (t, t))
    bu.nettoyer_anciennes_sauvegardes()
    assert len(list((racine / "auto").glob("*.sqlite3"))) == 15
    assert len(list((racine / "manuel").glob("*.sqlite3"))) == 30
    # on garde les plus récentes
    assert (racine / "auto" / "kis_planner_019.sqlite3").exists()
    assert not (racine / "auto" / "kis_planner_000.sqlite3").exists()
