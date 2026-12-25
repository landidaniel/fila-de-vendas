# Databricks notebook source
# Silver: tira a repetição entre arquivos e classifica cada linha.
from pyspark.sql import functions as F

dbutils.widgets.text("catalog", "fila_de_vendas_dev")
catalog = dbutils.widgets.get("catalog")

origem = f"{catalog}.bronze.vendas"
tabela = f"{catalog}.silver.vendas"

ARQUIVO_ANTIGO = "year_2009_2010.parquet"
ARQUIVO_NOVO = "year_2010_2011.parquet"

# Códigos que não são produto: frete, taxas, descontos, ajustes, testes e vales.
NAO_E_PRODUTO = r"^(POST|DOT|M|C2|C3|D|S|B|BANK CHARGES|ADJUST2?|AMAZONFEE|CRUK|TEST\d+|GIFT.*)$"

# COMMAND ----------

bronze = spark.table(origem)

# Pedidos que estão nos dois arquivos: ficamos só com a cópia do arquivo novo.
pedidos_novos = bronze.where(F.col("_arquivo_origem") == ARQUIVO_NOVO).select("invoice").distinct()
antigas = bronze.where(F.col("_arquivo_origem") == ARQUIVO_ANTIGO).join(pedidos_novos, "invoice", "left_anti")
novas = bronze.where(F.col("_arquivo_origem") == ARQUIVO_NOVO)
sem_repeticao = antigas.unionByName(novas)

# COMMAND ----------

codigo_produto = F.upper(F.trim("stock_code"))

tipo = (
    F.when(codigo_produto.rlike(NAO_E_PRODUTO) | (F.col("price") <= 0), "ajuste")
    .when(F.col("invoice").startswith("C"), "cancelamento")
    .otherwise("venda")
)

vendas = sem_repeticao.select(
    F.col("invoice").alias("pedido"),
    codigo_produto.alias("codigo_produto"),
    F.trim("description").alias("descricao"),
    F.col("quantity").alias("quantidade"),
    F.col("price").alias("preco_unitario"),
    F.round(F.col("quantity") * F.col("price"), 2).alias("valor"),
    F.col("invoice_date").alias("data_hora"),
    F.to_date("invoice_date").alias("data"),
    F.col("customer_id").alias("codigo_cliente"),
    F.col("country").alias("pais"),
    tipo.alias("tipo"),
    F.col("_arquivo_origem"),
)

vendas.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(tabela)

# COMMAND ----------

# Testes: se algum falhar, o job para aqui.
silver = spark.table(tabela)

repetidos = silver.groupBy("pedido").agg(F.countDistinct("_arquivo_origem").alias("n")).where("n > 1").count()
assert repetidos == 0, f"{repetidos} pedidos ainda estão nos dois arquivos"

pedidos_bronze = bronze.select("invoice").distinct().count()
pedidos_silver = silver.select("pedido").distinct().count()
assert pedidos_silver == pedidos_bronze, f"Pedidos na bronze: {pedidos_bronze}, na silver: {pedidos_silver}"

vendas_invalidas = silver.where("tipo = 'venda' AND (quantidade <= 0 OR valor < 0)").count()
assert vendas_invalidas == 0, f"{vendas_invalidas} vendas com quantidade ou valor inválido"

print(f"{tabela}: {silver.count():,} linhas")
