# Databricks notebook source
# Fila: os 200 clientes para ligar nesta semana, com o motivo de cada um.
import mlflow
import pandas as pd

dbutils.widgets.text("catalog", "fila_de_vendas_dev")
catalog = dbutils.widgets.get("catalog")
tabela = f"{catalog}.gold.fila_semanal"

CORTE_DA_FILA = "2011-12-10"  # o "hoje" do projeto
LIGACOES = 200
VAGAS_RECUPERAR = 20  # reservadas para bons clientes que estão sumindo

# COMMAND ----------

mlflow.set_registry_uri("databricks-uc")
modelo = mlflow.sklearn.load_model(f"models:/{catalog}.gold.propensao_compra@prod")
colunas_do_modelo = list(modelo.feature_names_in_)

clientes = spark.table(f"{catalog}.gold.features").where(f"corte = '{CORTE_DA_FILA}'").toPandas()
clientes[colunas_do_modelo] = clientes[colunas_do_modelo].astype("float64")
clientes["chance_7d"] = modelo.predict_proba(clientes[colunas_do_modelo])[:, 1].round(4)

# Aqui a gold.clientes pode entrar: ela não treina nada, e tudo nela já aconteceu antes de "hoje".
cadastro = spark.table(f"{catalog}.gold.clientes").select("codigo_cliente", "pais", "valor_liquido").toPandas()
clientes = clientes.merge(cadastro, on="codigo_cliente", how="left", validate="one_to_one")

# COMMAND ----------

# Grupo 1: quem tem mais chance de comprar nos próximos 7 dias.
comprar = clientes.sort_values(["chance_7d", "codigo_cliente"], ascending=[False, True]).head(
    LIGACOES - VAGAS_RECUPERAR
).assign(grupo="deve comprar")

# Grupo 2: comprava com regularidade, passou do dobro do tempo de costume e deixou mais dinheiro.
sumindo = clientes[
    ~clientes["codigo_cliente"].isin(comprar["codigo_cliente"])
    & clientes["dias_sem_comprar"].between(91, 365)
    & (clientes["pedidos_total"] >= 3)
    & (clientes["atraso_relativo"] >= 2)
]
recuperar = sumindo.sort_values(["valor_liquido", "codigo_cliente"], ascending=[False, True]).head(
    VAGAS_RECUPERAR
).assign(grupo="recuperar")

# COMMAND ----------


def escrever_motivo(c):
    """Resume o comportamento do cliente em uma frase para o vendedor."""
    dias = int(c.dias_sem_comprar)
    faz = "1 dia" if dias == 1 else f"{dias} dias"
    if c.grupo == "recuperar":
        return f"Comprava a cada {c.intervalo_medio:.0f} dias e está há {faz} sem comprar. Já deixou £ {c.valor_liquido:,.0f}."
    if 0.8 <= c.atraso_relativo <= 2:
        return f"Costuma comprar a cada {c.intervalo_medio:.0f} dias e já faz {faz}: está na hora."
    return f"Fez {int(c.pedidos_90d)} pedidos em 90 dias. Última compra há {faz}."


fila = pd.concat([comprar, recuperar], ignore_index=True)
fila["posicao"] = fila.index + 1
fila["motivo"] = [escrever_motivo(c) for c in fila.itertuples()]
fila["semana"] = pd.to_datetime(CORTE_DA_FILA).date()
fila = fila[["semana", "posicao", "grupo", "codigo_cliente", "pais", "chance_7d", "motivo", "valor_liquido"]]

# COMMAND ----------

# Testes: se a fila vier torta, ela não substitui a anterior.
assert len(fila) == LIGACOES, f"A fila tem {len(fila)} clientes, e não {LIGACOES}"
assert fila["codigo_cliente"].is_unique, "Há cliente repetido na fila"
assert (fila["grupo"] == "recuperar").sum() == VAGAS_RECUPERAR, "Faltou cliente para recuperar"
assert fila.notna().all().all(), "Há campo vazio na fila"

spark.createDataFrame(fila).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(tabela)
print(f"{tabela}: {len(fila)} clientes | compradores esperados: {fila['chance_7d'].sum():.0f}")
