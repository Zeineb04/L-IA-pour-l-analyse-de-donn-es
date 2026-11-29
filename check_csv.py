import duckdb
print(duckdb.sql("SELECT * FROM read_csv('data/test_ventes.csv', delim=';') LIMIT 3"))
