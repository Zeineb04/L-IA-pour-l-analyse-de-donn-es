"""Agent qui appelle les outils via le protocole MCP (client FastMCP en mémoire)."""
import asyncio
import json

import pandas as pd
import plotly.io as pio
from fastmcp import Client

from src import mcp_server
from src.agent.agent import Agent, MODEL


def call_tool(name: str, args: dict = None) -> dict:
    """Appelle un outil du serveur MCP et retourne sa réponse (JSON décodé)."""
    async def _run():
        async with Client(mcp_server.mcp) as client:
            result = await client.call_tool(name, args or {})
            return json.loads(result.content[0].text)
    return asyncio.run(_run())


class McpAgent(Agent):
    """Même cerveau que Agent (plan, mode global, synthèse), mais les outils passent par MCP."""

    def __init__(self, model: str = MODEL):
        # Le serveur MCP et l'agent partagent la même base DuckDB (même processus)
        super().__init__(mcp_server._state["con"], model)

    def load(self, path: str) -> dict:
        self.last_df = None
        return call_tool("load_file", {"path": path})

    def _do_diagnose(self, question: str) -> dict:
        d = call_tool("diagnose_data")
        with_nulls = [f"{c['name']} ({c['null_pct']}%)" for c in d["columns"] if c["null_pct"] > 0]
        summary = (f"{d['rows']} lignes, {d['cols']} colonnes, {d['duplicates']} doublons. "
                   "Colonnes avec valeurs manquantes : "
                   + (", ".join(with_nulls) if with_nulls else "aucune"))
        return {"summary": summary, "data": d}
        
    def _do_clean(self, question: str) -> dict:
        r = call_tool("clean_data")
        removed = r["cols_before"] - r["cols_after"]
        summary = (f"Lignes {r['rows_before']} → {r['rows_after']}, "
                   f"colonnes {r['cols_before']} → {r['cols_after']} "
                   f"({removed} colonnes supprimées car vides ou constantes)")
        return {"summary": summary, "details": r["log"]}

    def _do_query(self, question: str) -> dict:
        r = call_tool("run_query", {"question": question})
        if not r["success"]:
            raise RuntimeError(f"Échec SQL après {r.get('attempts')} tentatives")
        df = pd.DataFrame(r["rows"])
        self.last_df = df
        return {"summary": f"{r['n_rows']} ligne(s), {r['attempts']} tentative(s)",
                "sql": r["sql"], "attempts": r["attempts"], "data": df}

    def _do_chart(self, question: str) -> dict:
        r = call_tool("make_chart_from_last", {"title": question})
        if not r["success"]:
            raise RuntimeError(r["error"])
        fig = pio.from_json(r["figure"]) if r["figure"] else None
        return {"summary": r["message"], "fig": fig, "chart_type": r["chart_type"]}