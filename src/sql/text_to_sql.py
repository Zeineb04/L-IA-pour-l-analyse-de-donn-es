"""Génération de SQL + exécution + auto-correction via Ollama."""
import re

import duckdb
import ollama

from src.sql.validator import is_safe_sql

MODEL = "qwen2.5-coder:3b"

SYSTEM_PROMPT = """Tu es un expert SQL pour DuckDB.
Tu dois répondre UNIQUEMENT avec une requête SQL SELECT valide.
N'écris aucun texte avant ou après la requête.
N'utilise jamais DROP, DELETE, UPDATE, INSERT, CREATE, ALTER, COPY, ATTACH.
Utilise UNIQUEMENT le nom de table et les colonnes fournis.

Règles importantes :
- Une ligne de la table = un enregistrement (ex : un point de charge). Pour compter
  des enregistrements, utilise COUNT(*).
- Pour compter des entités uniques (ex : des stations), utilise COUNT(DISTINCT colonne_identifiant).
  Une colonne d'identifiant a un nombre de valeurs distinctes inférieur au nombre de lignes
  quand l'entité apparaît sur plusieurs lignes.
- Une colonne qui contient un total propre à un groupe répété sur chaque ligne du groupe
  (ex : nbre_pdc = nombre de points de charge de la station) ne doit JAMAIS être additionnée
  avec SUM ou AVG. Utilise COUNT(*), ou MAX par groupe.
- Pour un classement d'entités (top N), utilise GROUP BY pour qu'une entité n'apparaisse
  qu'une seule fois, puis ORDER BY ... DESC LIMIT N.
"""


def get_schema(con, table: str = "clean") -> str:
    """Retourne le schéma (avec nombre de valeurs distinctes) + 3 lignes d'exemple."""
    n_rows = con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
    cols = con.execute(f'DESCRIBE "{table}"').fetchall()
    schema_lines = []
    id_cols = []
    for c in cols:
        name = c[0]
        distinct = con.execute(
            f'SELECT COUNT(DISTINCT "{name}") FROM "{table}"'
        ).fetchone()[0]
        line = f"- {name} ({c[1]}, {distinct} valeurs distinctes)"
        # Colonne d'identifiant dont les valeurs se répètent : une entité sur plusieurs lignes
        if re.search(r"(^|_)id(_|$)", name) and 1 < distinct < n_rows:
            line += " <- identifiant répété : utiliser COUNT(DISTINCT) pour compter les entités"
            id_cols.append(name)
        schema_lines.append(line)
    sample = con.execute(f'SELECT * FROM "{table}" LIMIT 3').fetchdf()
    sample_str = sample.to_string(index=False)

    hint = f"\n\nExemple : pour compter les enregistrements, utilise SELECT COUNT(*) FROM {table}"
    if id_cols:
        hint += (f"\nExemple : pour compter les entités uniques, utilise "
                 f"SELECT COUNT(DISTINCT {id_cols[0]}) FROM {table}")
    return (
        f"Nom de la table : {table} ({n_rows} lignes)\n\n"
        f"Colonnes :\n" + "\n".join(schema_lines) +
        hint +
        f"\n\nExemples de lignes :\n{sample_str}"
    )


def _clean_sql(text: str) -> str:
    """Retire les balises de code éventuelles autour de la requête."""
    fence = chr(96) * 3
    text = text.strip()
    if fence in text:
        parts = text.split(fence)
        text = parts[1] if len(parts) > 1 else parts[0]
        if text.lower().startswith("sql"):
            text = text[3:]
    return text.strip()


def text_to_sql(question: str, schema: str, model: str = MODEL,
                previous_sql: str = None, error: str = None) -> dict:
    """Génère une requête SQL. Si previous_sql et error sont fournis, demande une correction."""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"{schema}\n\nQuestion : {question}"},
    ]
    if previous_sql and error:
        messages.append({"role": "assistant", "content": previous_sql})
        messages.append({"role": "user", "content":
                         f"Cette requête a échoué : {error}\n"
                         "Corrige-la. Réponds uniquement avec la requête SQL."})
    try:
        response = ollama.chat(model=model, messages=messages, options={"temperature": 0.1})
        sql = _clean_sql(response["message"]["content"])
        safe, err = is_safe_sql(sql)
        return {"sql": sql, "safe": safe, "error": err if not safe else None}
    except Exception as e:
        return {"sql": None, "safe": False, "error": str(e)}


def run_sql_with_retry(con: duckdb.DuckDBPyConnection, question: str,
                       table: str = "clean", max_retries: int = 3,
                       model: str = MODEL) -> dict:
    """Génère une requête SQL, l'exécute, et corrige automatiquement en cas d'erreur."""
    schema = get_schema(con, table)
    history = []
    previous_sql, error = None, None

    for attempt in range(1, max_retries + 1):
        result = text_to_sql(question, schema, model=model,
                             previous_sql=previous_sql, error=error)
        sql = result["sql"]
        history.append({"attempt": attempt, "sql": sql, "safe": result["safe"]})

        if not result["safe"]:
            error, previous_sql = result["error"], sql
            history[-1]["error"] = error
            continue

        try:
            df = con.execute(sql).fetchdf()
            return {"success": True, "sql": sql, "data": df,
                    "attempts": attempt, "history": history}
        except Exception as e:
            error, previous_sql = str(e), sql
            history[-1]["error"] = error

    return {"success": False, "sql": previous_sql, "data": None,
            "attempts": max_retries, "history": history,
            "error": "Échec après plusieurs tentatives"}