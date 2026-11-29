"""Validateur de sécurité SQL : un seul SELECT, sur les tables autorisées uniquement."""
import sqlglot
from sqlglot import exp

ALLOWED_TABLES = {"raw", "clean"}

BLOCKED_FUNCS = {
    "glob", "getenv", "current_setting", "query", "query_table", "sniff_csv",
    "parquet_scan", "parquet_metadata", "parquet_schema", "sqlite_scan",
    "postgres_scan", "iceberg_scan", "delta_scan", "load_extension",
}
BLOCKED_PREFIXES = ("read_", "duckdb_", "pragma_")


def is_safe_sql(query: str, allowed_tables=None) -> tuple[bool, str]:
    """
    Retourne (True, "") si la requête est sûre, sinon (False, message d'erreur).
    Règles : une seule requête, de type SELECT, qui ne lit que les tables autorisées,
    sans fonction de lecture de fichier ni fonction système.
    """
    allowed = {t.lower() for t in (allowed_tables or ALLOWED_TABLES)}
    query = query.strip().rstrip(";").strip()
    if not query:
        return False, "Requête vide"

    try:
        parsed = sqlglot.parse(query, read="duckdb")
    except Exception as e:
        return False, f"Erreur de parsing SQL : {e}"

    if not parsed or len(parsed) != 1 or parsed[0] is None:
        return False, "Une seule requête est autorisée"

    statement = parsed[0]
    if not isinstance(statement, (exp.Select, exp.Union)):
        return False, "Seules les requêtes SELECT sont autorisées"

    # Tables : uniquement celles autorisées (ou les CTE définies dans la requête)
    cte_names = {c.alias.lower() for c in statement.find_all(exp.CTE) if c.alias}
    for table in statement.find_all(exp.Table):
        name = (table.name or "").lower()
        if table.db or table.catalog:
            return False, "Les noms de table qualifiés (schéma.table) sont interdits"
        if name not in allowed and name not in cte_names:
            return False, f"Accès interdit à '{table.name or 'source inconnue'}' : tables autorisées = {sorted(allowed)}"

    # Fonctions : pas de lecture de fichiers ni de fonctions système
    for func in statement.find_all(exp.Func):
        fname = (func.name if isinstance(func, exp.Anonymous) else func.sql_name()).lower()
        if fname in BLOCKED_FUNCS or fname.startswith(BLOCKED_PREFIXES):
            return False, f"Fonction interdite : {fname}"

    return True, ""