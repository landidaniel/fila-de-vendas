# Databricks notebook source
# Gold: uma tabela de pedidos e uma de clientes, prontas para análise.
from pyspark.sql import functions as F

dbutils.widgets.text("catalog", "fila_de_vendas_dev")
catalog = dbutils.widgets.get("catalog")

vendas = spark.table(f"{catalog}.silver.vendas")
tabela_pedidos = f"{catalog}.gold.pedidos"
tabela_clientes = f"{catalog}.gold.clientes"

# Só dá para ligar para quem tem código de cliente.
com_cliente = vendas.where("codigo_cliente IS NOT NULL")

# COMMAND ----------

# Uma linha por pedido de venda.
pedidos = (
    com_cliente.where("tipo = 'venda'")
    .groupBy("pedido", "codigo_cliente")
    .agg(
        F.min("data").alias("data"),
        F.countDistinct("codigo_produto").alias("produtos_diferentes"),
        F.sum("quantidade").alias("unidades"),
        F.round(F.sum("valor"), 2).alias("valor"),
    )
)

pedidos.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(tabela_pedidos)

# COMMAND ----------

# Uma linha por cliente, descontando o que foi cancelado.
compras = (
    spark.table(tabela_pedidos)
    .groupBy("codigo_cliente")
    .agg(
        F.min("data").alias("primeira_compra"),
        F.max("data").alias("ultima_compra"),
        F.count("*").alias("pedidos"),
        F.round(F.sum("valor"), 2).alias("valor_comprado"),
    )
)

cancelamentos = (
    com_cliente.where("tipo = 'cancelamento'")
    .groupBy("codigo_cliente")
    .agg(
        F.round(-F.sum("valor"), 2).alias("valor_cancelado"),
    )
)

pais = com_cliente.groupBy("codigo_cliente").agg(F.max_by("pais", "data_hora").alias("pais"))

clientes = (
    compras.join(cancelamentos, "codigo_cliente", "left")
    .join(pais, "codigo_cliente", "left")
    .fillna(0, subset=["valor_cancelado"])
    .withColumn("valor_liquido", F.round(F.col("valor_comprado") - F.col("valor_cancelado"), 2))
)

clientes.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(tabela_clientes)

# COMMAND ----------

# Testes: se algum falhar, o job para aqui.
gold_pedidos = spark.table(tabela_pedidos)
gold_clientes = spark.table(tabela_clientes)

assert gold_pedidos.count() == gold_pedidos.select("pedido").distinct().count(), "Há pedido repetido"
assert gold_clientes.count() == gold_clientes.select("codigo_cliente").distinct().count(), "Há cliente repetido"

total_silver = com_cliente.where("tipo = 'venda'").agg(F.sum("valor")).first()[0]
total_pedidos = gold_pedidos.agg(F.sum("valor")).first()[0]
total_clientes = gold_clientes.agg(F.sum("valor_comprado")).first()[0]
assert abs(total_silver - total_pedidos) < 1, f"Silver: {total_silver:.2f}, pedidos: {total_pedidos:.2f}"
assert abs(total_silver - total_clientes) < 1, f"Silver: {total_silver:.2f}, clientes: {total_clientes:.2f}"

print(f"Pedidos: {gold_pedidos.count():,} | Clientes: {gold_clientes.count():,} | Vendas: £ {total_pedidos:,.2f}")
