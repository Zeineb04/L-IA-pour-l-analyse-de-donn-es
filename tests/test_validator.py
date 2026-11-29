import pytest
from src.sql.validator import is_safe_sql

SAFE = [
    "SELECT COUNT(*) FROM clean",
    "SELECT region, COUNT(*) AS n FROM raw GROUP BY region ORDER BY n DESC LIMIT 5",
    "WITH t AS (SELECT * FROM clean) SELECT * FROM t",
    "SELECT 1",
]

UNSAFE = [
    "DROP TABLE clean",
    "SELECT 1; DROP TABLE clean",
    "DELETE FROM clean",
    "SELECT * FROM read_csv('secret.csv')",
    "SELECT * FROM read_text('secret.txt')",
    "SELECT * FROM 'data/other.csv'",
    'SELECT * FROM "other.csv"',
    "SELECT * FROM main.clean",
    "SELECT * FROM duckdb_tables()",
    "SELECT getenv('PATH')",
    "SELECT * FROM unknown_table",
]


@pytest.mark.parametrize("sql", SAFE)
def test_safe(sql):
    assert is_safe_sql(sql)[0] is True


@pytest.mark.parametrize("sql", UNSAFE)
def test_unsafe(sql):
    assert is_safe_sql(sql)[0] is False