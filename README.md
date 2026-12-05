# Agent IA d'analyse de données

Projet « L'IA pour l'analyse de données » (2026-2027), **version avancée : agent IA autonome**.

L'utilisateur importe un fichier CSV ou Excel et formule une demande en langage naturel. Un agent s'appuyant sur un petit modèle de langage (SLM) quantifié, exécuté en local avec Ollama, choisit les opérations à effectuer, les enchaîne (diagnostic, nettoyage, requête SQL, graphique), corrige seul ses erreurs SQL, puis présente les opérations réalisées et leurs résultats.

Jeu de données de démonstration : *Liste des bornes de recharge ouvertes au public (IRVE)*, publié par Driveco sur data.gouv.fr (licence ODbL). L'application est générique : elle fonctionne sur n'importe quel fichier CSV ou Excel.

**Équipe :** _Prénom Nom_ et _Prénom Nom_

---

## Fonctionnalités

- **Import** de fichiers CSV (détection du séparateur et de l'encodage, avec solutions de repli) et Excel.
- **Diagnostic** : nombre de lignes et de colonnes, types, valeurs manquantes, doublons.
- **Nettoyage** : suppression des doublons, des colonnes vides ou constantes ; création d'une table `clean`.
- **Text-to-SQL** : la question est traduite en requête DuckDB, validée, exécutée, puis corrigée automatiquement en cas d'erreur (3 tentatives maximum).
- **Graphiques Plotly** choisis par des règles déterministes (catégorie + nombre : barres ; date + nombre : courbe ; deux nombres : nuage de points).
- **Synthèse textuelle** rédigée par le SLM à partir des résultats.
- **Mode global** : « Analyse ce jeu de données » enchaîne diagnostic, nettoyage et plusieurs explorations avec graphiques.
- **Serveur MCP (FastMCP)** : les outils sont exposés selon le protocole MCP et l'agent peut les appeler par ce biais.
- **Historique** des opérations de l'agent dans l'interface Streamlit.

## Architecture

```
Interface Streamlit (app.py)
        │  demande + journal des opérations
        ▼
Agent (src/agent/)
   1. Planification : le SLM choisit des étapes dans une liste fixe (JSON),
      avec un plan de secours par mots-clés si la réponse est invalide
   2. Exécution : les outils sont appelés dans l'ordre logique
   3. Synthèse : le SLM résume les opérations
        │
        ▼  appels directs, ou via le protocole MCP (src/mcp_server.py)
Outils
   ├── load_file       chargement dans DuckDB (table raw)
   ├── diagnose_data   diagnostic de qualité
   ├── clean_data      nettoyage (table clean)
   ├── run_query       Text-to-SQL + validation + retry
   └── make_chart      graphique Plotly adapté au résultat
        │
        ▼
DuckDB  (raw → clean → résultats de requêtes)
```

**Principe de conception :** le SLM (3 milliards de paramètres) ne fait que de petits choix (quelles étapes, quelle requête SQL, quelle synthèse). Le diagnostic, le nettoyage, le choix du graphique et le contrôle de sécurité sont du code Python déterministe, ce qui rend l'agent fiable sur un jeu de données inconnu.

### Sécurité des requêtes SQL

Le fichier `src/sql/validator.py` valide chaque requête générée avant son exécution :

- une seule requête, de type `SELECT` uniquement ;
- accès limité aux tables autorisées (`raw`, `clean`) et aux CTE définies dans la requête ;
- noms de table qualifiés interdits ;
- fonctions de lecture de fichiers (`read_*`), fonctions système (`duckdb_*`, `getenv`, `glob`, etc.) interdites.

Le fichier `tests/test_validator.py` vérifie 4 requêtes légitimes et 11 requêtes dangereuses.

## Structure du dépôt

```
├── app.py                  # interface Streamlit
├── requirements.txt
├── src/
│   ├── data/
│   │   ├── loader.py       # import CSV/Excel, noms de colonnes normalisés
│   │   ├── diagnostic.py   # diagnostic de qualité
│   │   └── cleaner.py      # nettoyage
│   ├── sql/
│   │   ├── text_to_sql.py  # génération SQL + retry
│   │   └── validator.py    # contrôle de sécurité
│   ├── viz/charts.py       # choix automatique du graphique
│   ├── agent/
│   │   ├── agent.py        # planification, exécution, synthèse
│   │   └── mcp_agent.py    # variante qui appelle les outils via MCP
│   └── mcp_server.py       # serveur FastMCP
├── tests/test_pipeline.py  # tests pytest (sans modèle de langage)
├── tests/test_validator.py # tests du contrôle de sécurité SQL
├── notebooks/
│   └── 01_analyse_irve.ipynb  # cycle complet d'analyse (version notebook)
├── test_*.py               # scripts de démonstration (nécessitent Ollama)
└── data/                   # jeux de données (IRVE Driveco inclus)
```

## Installation (Windows, PowerShell)

Prérequis : Python 3.10 ou plus récent, Git, et [Ollama](https://ollama.com).

```powershell
git clone <url-du-depot>
cd <dossier-du-depot>
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
ollama pull qwen2.5-coder:3b
```

Le modèle `qwen2.5-coder:3b` est distribué par Ollama sous forme quantifiée (4 bits par défaut).

Le jeu IRVE (`data/20260721-irve-driveco.csv`, source : data.gouv.fr, Driveco, licence ODbL) est fourni dans le dépôt. Tout autre fichier CSV ou Excel peut être importé directement dans l'interface.

## Lancer l'application

L'application Ollama doit être démarrée, puis :

```powershell
streamlit run app.py
```

Dans la page :

1. importer un fichier CSV ou Excel dans la barre latérale ;
2. (facultatif) cocher « Utiliser les outils via MCP » ;
3. saisir une demande, par exemple :
   - `Analyse ce jeu de données`
   - `Fais un diagnostic des données puis nettoie-les`
   - `Combien de stations y a-t-il ?`
   - `Montre les 5 stations avec le plus de points de charge sous forme de graphique`

Chaque réponse affiche le plan, une rubrique par étape (diagnostic, journal de nettoyage, requête SQL et résultat, graphique interactif) et une synthèse.

## Tests

Tests automatiques, sans modèle de langage (rapides) : validateur SQL, chargement, diagnostic, nettoyage, choix des graphiques et logique de planification.

```powershell
python -m pytest -v
```

Scripts de démonstration (Ollama doit être démarré) :

```powershell
python test_fix.py        # questions de référence sur le jeu IRVE
python test_agent.py      # agent, appels directs
python test_mcp.py        # outils du serveur MCP
python test_mcp_agent.py  # agent, appels via MCP
```

## Notebook (version minimale)

`notebooks/01_analyse_irve.ipynb` déroule le cycle complet sur le jeu IRVE : importation, diagnostic, détection d'anomalies, nettoyage (avec justification des choix d'imputation et de traitement des valeurs aberrantes), transformations et normalisation, statistiques descriptives, graphiques, corrélations et conclusion critique. Les résultats sont déjà affichés dans le fichier.

## Limites connues

- Un modèle de 3 milliards de paramètres peut produire une requête SQL valide mais de sens incorrect. Les règles du prompt et les indications ajoutées au schéma réduisent ce risque sans le supprimer : il faut vérifier la requête affichée.
- La synthèse textuelle peut contenir de petites erreurs de formulation. **Le journal des opérations est la référence fiable.**
- Les explorations automatiques du mode global reposent sur des heuristiques génériques (types de colonnes, nombre de valeurs distinctes) et non sur une connaissance métier du jeu de données.
- Sur le jeu IRVE, la colonne `nbre_pdc` répète le total d'une station sur chacune de ses lignes : les agrégations sur cette colonne sont pondérées par la taille des stations.
- Les données restent sur la machine locale : aucun appel à un service cloud n'est effectué.

## Données et licence

Jeu de démonstration : Driveco, *Liste des bornes de recharge ouvertes au public*, data.gouv.fr, licence ODbL (mention de la source obligatoire).
