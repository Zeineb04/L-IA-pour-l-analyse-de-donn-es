from src.agent.mcp_agent import McpAgent

agent = McpAgent()
print(agent.load("data/test_ventes.csv"))

for req in ["Fais un diagnostic des données puis nettoie-les",
            "Montre le total de la quantité par région en graphique",
            "Analyse ce jeu de données"]:
    print("\n" + "=" * 60)
    print("Demande :", req)
    out = agent.run(req)
    print("Plan :", out["steps"])
    for e in out["log"]:
        print(f"  [{e['status']}] {e['step']} → {e.get('summary', '')[:120]}")
    print("Synthèse :", out["summary"])