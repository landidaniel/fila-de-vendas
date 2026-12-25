"""Primeiro olhar na base Online Retail II, sem mudar nada."""

import pandas as pd

abas = pd.read_excel("data/online_retail_II.xlsx", sheet_name=None, engine="calamine")

for nome, tabela in abas.items():
    print("\nABA:", nome, "|", f"{len(tabela):,} linhas")
    print(tabela.head(3).to_string())
    vazios = tabela.isna().sum()
    print("Vazios:", vazios[vazios > 0].to_dict())
    print("Período:", tabela["InvoiceDate"].min(), "até", tabela["InvoiceDate"].max())
