"""Tests de la chaîne de traitement, sans modèle de langage (rapides et déterministes)."""
import duckdb
import pandas as pd
import pytest

from src.data.cleaner import clean_table
from src.data.diagnostic import diagnose
from src.data.loader import load_dataset, normalize_name
from src.viz.charts import make_chart
from src.agent.agent import fallback_plan, fix_plan, is_global

# Jeu volontairement « sale » : séparateur ;, accents, espaces dans les noms,
# une valeur manquante (quantité) et une ligne en double.
VENTES = """Date commande;Région;Catégorie produit;Quantité;Prix unitaire (€);Client
2026-01-05;Île-de-France;Informatique;3;450.5;Dupont
2026-01-07;Occitanie;Mobilier;10;85.0;Martin
2026-01-12;Bretagne;Informatique;2;1200.0;Durand
2026-01-15;Île-de-France;Papeterie;50;2.5;Bernard
2026-01-20;Occitanie;Informatique;;640.0;Petit
2026-02-02;Bretagne;Mobilier;4;230.0;Robert
2026-02-09;Île-de-France;Informatique;1;1500.0;Richard
2026-02-14;Occitanie;Papeterie;120;1.9;Moreau
2026-02-21;Bretagne;Papeterie;80;2.2;Simon
2026-03-03;Île-de-France;Mobilier;6;310.0;Laurent
2026-03-10;Occitanie;Informatique;5;700.0;Lefebvre
2026-03-10;Occitanie;Informatique;5;700.0;Lefebvre
"""


@pytest.fixture
def con(tmp_path):
    path = tmp_path / "ventes.csv"
    path.write_text(VENTES, encoding="utf-8")
    c = duckdb.connect()
    load_dataset(str(path), c)
    return c


# ---------- chargement ----------
def test_normalize_name():
    assert normalize_name("Prix unitaire (€)") == "prix_unitaire"
    assert normalize_name("Région") == "region"
    assert normalize_name("2e colonne") == "c_2e_colonne"


def test_load_dataset_normalizes_columns(con):
    cols = [c[0] for c in con.execute('DESCRIBE "raw"').fetchall()]
    assert cols == ["date_commande", "region", "categorie_produit",
                    "quantite", "prix_unitaire", "client"]
    assert con.execute('SELECT COUNT(*) FROM "raw"').fetchone()[0] == 12


# ---------- diagnostic ----------
def test_diagnose_finds_duplicate_and_missing(con):
    d = diagnose(con, "raw")
    assert d["rows"] == 12
    assert d["cols"] == 6
    assert d["duplicates"] == 1
    by_name = {c["name"]: c for c in d["columns"]}
    assert by_name["quantite"]["null_pct"] == 8.3
    assert by_name["region"]["distinct"] == 3


# ---------- nettoyage ----------
def test_clean_removes_duplicate_and_keeps_raw(con):
    r = clean_table(con, drop_constant=True)
    assert (r["rows_before"], r["rows_after"]) == (12, 11)
    assert con.execute('SELECT COUNT(*) FROM "raw"').fetchone()[0] == 12  # raw intacte
    assert con.execute('SELECT COUNT(*) FROM "clean"').fetchone()[0] == 11


def test_clean_imputes_missing_numeric(con):
    r = clean_table(con, impute=True)
    assert con.execute('SELECT COUNT(*) FROM "clean" WHERE quantite IS NULL').fetchone()[0] == 0
    assert any("imputées" in line for line in r["log"])


def test_clean_outliers_option_runs(con):
    r = clean_table(con, outliers="clip")
    assert r["rows_after"] == 11


# ---------- graphiques ----------
def test_chart_bar_for_category_and_number():
    df = pd.DataFrame({"region": ["A", "B", "C"], "total": [3, 2, 1]})
    assert make_chart(df)["type"] == "bar"


def test_chart_line_for_date_and_number():
    df = pd.DataFrame({"jour": pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-03"]),
                       "valeur": [1, 2, 3]})
    assert make_chart(df)["type"] == "line"


def test_chart_scatter_for_two_numbers():
    df = pd.DataFrame({"x": [1, 2, 3], "y": [3, 1, 2]})
    assert make_chart(df)["type"] == "scatter"


def test_chart_metric_for_single_value_and_none_for_empty():
    assert make_chart(pd.DataFrame({"n": [42]}))["type"] == "metric"
    assert make_chart(pd.DataFrame())["fig"] is None


# ---------- logique de l'agent (sans appel au modèle) ----------
def test_fix_plan_orders_steps_and_adds_query_for_chart():
    assert fix_plan(["chart"]) == ["query", "chart"]
    assert fix_plan(["clean", "inconnu", "diagnose"]) == ["diagnose", "clean"]


def test_is_global_detects_global_requests():
    assert is_global("Analyse ce jeu de données")
    assert not is_global("Combien de lignes y a-t-il ?")


def test_fallback_plan_by_keywords():
    assert fallback_plan("Nettoie les données")[0] == ["clean"]
    assert "query" in fallback_plan("Combien de lignes ?")[0]
