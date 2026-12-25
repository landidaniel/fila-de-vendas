"""Transforma cada aba do Excel em um arquivo Parquet, sem corrigir nada."""

from pathlib import Path

import pandas as pd

ORIGEM = "data/online_retail_II.xlsx"
DESTINO = Path("data/parquet")
COLUNAS_DE_TEXTO = ["Invoice", "StockCode", "Description", "Country"]

DESTINO.mkdir(parents=True, exist_ok=True)
abas = pd.read_excel(ORIGEM, sheet_name=None, engine="calamine")

for nome, tabela in abas.items():
    # Estas colunas misturam números e letras, então guardamos tudo como texto.
    tabela[COLUNAS_DE_TEXTO] = tabela[COLUNAS_DE_TEXTO].astype("string")
    # Código de cliente é inteiro: 13085, e não 13085.0.
    tabela["Customer ID"] = tabela["Customer ID"].astype("Int64")

    arquivo = DESTINO / (nome.lower().replace(" ", "_").replace("-", "_") + ".parquet")
    tabela.to_parquet(arquivo, index=False, coerce_timestamps="us")
    print(f"{arquivo}: {len(tabela):,} linhas")
