# Databricks notebook source
# Bronze: junta os arquivos em uma tabela, sem corrigir nada.
from pyspark.sql import functions as F

dbutils.widgets.text("catalog", "fila_de_vendas_dev")
catalog = dbutils.widgets.get("catalog")

pasta = f"/Volumes/{catalog}/bronze/arquivos/"
tabela = f"{catalog}.bronze.vendas"

# COMMAND ----------

arquivos = spark.read.parquet(pasta)

vendas = arquivos.select(
    F.col("Invoice").alias("invoice"),
    F.col("StockCode").alias("stock_code"),
    F.col("Description").alias("description"),
    F.col("Quantity").alias("quantity"),
    F.col("InvoiceDate").alias("invoice_date"),
    F.col("Price").alias("price"),
    F.col("Customer ID").alias("customer_id"),
    F.col("Country").alias("country"),
    F.col("_metadata.file_name").alias("_arquivo_origem"),
    F.current_timestamp().alias("_carregado_em"),
)

vendas.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(tabela)

# COMMAND ----------

# Teste: nenhuma linha pode sumir ou aparecer no caminho.
linhas_arquivos = arquivos.count()
linhas_tabela = spark.table(tabela).count()

assert linhas_tabela > 0, "A tabela bronze ficou vazia"
assert linhas_tabela == linhas_arquivos, f"Arquivos: {linhas_arquivos}, tabela: {linhas_tabela}"

print(f"{tabela}: {linhas_tabela:,} linhas")
