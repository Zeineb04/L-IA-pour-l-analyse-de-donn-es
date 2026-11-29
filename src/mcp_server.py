"""Serveur MCP (FastMCP) : expose les outils d'analyse de données."""
import json

import duckdb
from fastmcp import FastMCP

from src.data.loader import load_dataset
from src.data.diagnostic import diagnose
from src.data.cleaner import clean_table
from src.sql.text_to_sql import run_sql_with_retry
from src.viz.charts import make_chart

mcp = FastMCP("analyse-donnees")

# État partagé par les outils : une base DuckDB et le dernier résultat
_state = {"con": duckdb.connect(), "last_df": None}


def _table() -> str:
    tables = [t[0] for t in _state["con"].execute("SHOW TABLES").fetchall()]
    return "clean" if "clean" in tables else "raw"


@mcp.tool()
def load_file(path: str) -> dict:
    """Charge un fichier CSV ou Excel dans la base (table 'raw')."""
    con = _state["con"]
    con.execute('DROP TABLE IF EXISTS "clean"')
    load_dataset(path, con)
    _state["last_df"] = None
    rows = con.execute('SELECT COUNT(*) FROM "raw"').fetchone()[0]
    cols = [c[0] for c in con.execute('DESCRIBE "raw"').fetchall()]
    return {"rows": rows, "columns": cols}


@mcp.tool()
def diagnose_data() -> dict:
    """Diagnostic de qualité : lignes, colonnes, valeurs manquantes, doublons."""
    return diagnose(_state["con"], _table())


@mcp.tool()
def clean_data() -> dict:
    """Nettoie les données (colonnes vides ou constantes, doublons) dans la table 'clean'."""
    r = clean_table(_state["con"], drop_constant=True)
    return {k: v for k, v in r.items() if k in ("rows_before", "rows_after", "cols_before", "cols_after", "log")}


@mcp.tool()
def run_query(question: str) -> dict:
    """Répond à une question en langage naturel : génère du SQL sécurisé, l'exécute, corrige en cas d'erreur."""
    r = run_sql_with_retry(_state["con"], question, table=_table())
    if not r["success"]:
        return {"success": False, "error": r.get("error"), "attempts": r["attempts"]}
    _state["last_df"] = r["data"]
    rows = json.loads(r["data"].head(50).to_json(orient="records", date_format="iso"))
    return {"success": True, "sql": r["sql"], "attempts": r["attempts"],
            "n_rows": len(r["data"]), "rows": rows}


@mcp.tool()
def make_chart_from_last(title: str = "") -> dict:
    """Génère un graphique Plotly adapté au dernier résultat de requête."""
    if _state["last_df"] is None:
        return {"success": False, "error": "Aucun résultat de requête à représenter"}
    c = make_chart(_state["last_df"], title)
    fig_json = c["fig"].to_json() if c["fig"] is not None else None
    return {"success": True, "chart_type": c["type"], "message": c["message"], "figure": fig_json}


if __name__ == "__main__":
    mcp.run()