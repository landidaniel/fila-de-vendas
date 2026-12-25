# Databricks notebook source
# Features: como cada cliente estava em cada segunda-feira, e se ele comprou nos 7 dias seguintes.
from pyspark.sql import functions as F

dbutils.widgets.text("catalog", "fila_de_vendas_dev")
catalog = dbutils.widgets.get("catalog")
tabela = f"{catalog}.gold.features"

PRIMEIRO_CORTE = "2010-06-07"  # segunda-feira, já com 6 meses de histórico
ULTIMO_CORTE = "2011-11-28"  # última segunda com os 7 dias seguintes completos na base
CORTE_DA_FILA = "2011-12-10"  # o "hoje" do projeto: um dia depois do fim da base
SEMANA_FECHADA = "2010-12-27"  # nenhuma venda na semana do Ano-Novo: não ensina nada
JANELA_DIAS = 7

# COMMAND ----------

pedidos = spark.table(f"{catalog}.gold.pedidos").select(
    "codigo_cliente", "pedido", "data", "valor", "produtos_diferentes"
)
cancelamentos = (
    spark.table(f"{catalog}.silver.vendas")
    .where("tipo = 'cancelamento' AND codigo_cliente IS NOT NULL")
    .select("codigo_cliente", "data", (-F.col("valor")).alias("valor_cancelado"))
)

cortes = spark.sql(f"""
    SELECT EXPLODE(SEQUENCE(DATE'{PRIMEIRO_CORTE}', DATE'{ULTIMO_CORTE}', INTERVAL 7 DAYS)) AS corte
    UNION ALL
    SELECT DATE'{CORTE_DA_FILA}'
""").where(F.col("corte") != F.lit(SEMANA_FECHADA).cast("date"))

# COMMAND ----------

# A regra mais importante do arquivo: só entra o que aconteceu ANTES do corte.
historico = pedidos.join(F.broadcast(cortes), F.col("data") < F.col("corte"))
historico_cancelado = cancelamentos.join(F.broadcast(cortes), F.col("data") < F.col("corte"))


def nos_ultimos(dias, valor):
    """Soma o valor só se a data está nos últimos dias antes do corte."""
    return F.sum(F.when(F.col("data") >= F.date_sub("corte", dias), valor).otherwise(0))


compras = historico.groupBy("corte", "codigo_cliente").agg(
    F.datediff("corte", F.max("data")).alias("dias_sem_comprar"),
    F.datediff("corte", F.min("data")).alias("dias_de_casa"),
    F.count("*").alias("pedidos_total"),
    F.countDistinct("data").alias("dias_com_compra"),
    nos_ultimos(30, F.lit(1)).alias("pedidos_30d"),
    nos_ultimos(90, F.lit(1)).alias("pedidos_90d"),
    nos_ultimos(180, F.lit(1)).alias("pedidos_180d"),
    F.round(nos_ultimos(180, F.col("valor")), 2).alias("valor_180d"),
    F.round(F.avg("valor"), 2).alias("ticket_medio"),
    F.round(F.avg("produtos_diferentes"), 1).alias("produtos_por_pedido"),
)

cancelado = historico_cancelado.groupBy("corte", "codigo_cliente").agg(
    F.round(nos_ultimos(180, F.col("valor_cancelado")), 2).alias("cancelado_180d")
)

# COMMAND ----------

# O ritmo de cada cliente: de quantos em quantos dias ele costuma comprar.
# Quem comprou em um dia só não tem ritmo, então fica vazio (e não zero).
intervalo = (F.col("dias_de_casa") - F.col("dias_sem_comprar")) / F.nullif(F.col("dias_com_compra") - 1, F.lit(0))

features = (
    compras.join(cancelado, ["corte", "codigo_cliente"], "left")
    .fillna(0, subset=["cancelado_180d"])
    .withColumn("intervalo_medio", F.round(intervalo, 1))
    # 1 = está na hora de comprar; 2 = já passou o dobro do tempo de costume.
    .withColumn("atraso_relativo", F.round(F.col("dias_sem_comprar") / intervalo, 2))
)

# COMMAND ----------

# As respostas, que só existem no futuro do corte: comprou nos 7 dias seguintes? Quanto gastou?
# O modelo aprende a primeira. A segunda só serve para medir o resultado em dinheiro.
compraram = (
    pedidos.join(
        F.broadcast(cortes),
        (F.col("data") >= F.col("corte")) & (F.col("data") < F.date_add("corte", JANELA_DIAS)),
    )
    .groupBy("corte", "codigo_cliente")
    .agg(F.lit(1).alias("comprou"), F.round(F.sum("valor"), 2).alias("gastou"))
)

tem_futuro = F.col("corte") <= F.lit(ULTIMO_CORTE).cast("date")

final = (
    features.join(compraram, ["corte", "codigo_cliente"], "left")
    .withColumn("comprou_em_7d", F.when(tem_futuro, F.coalesce("comprou", F.lit(0))))
    .withColumn("gastou_em_7d", F.when(tem_futuro, F.coalesce("gastou", F.lit(0.0))))
    .drop("comprou", "gastou")
)

final.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(tabela)

# COMMAND ----------

# Testes: se algum falhar, o job para aqui.
gold = spark.table(tabela)

repetidas = gold.groupBy("corte", "codigo_cliente").count().where("count > 1").count()
assert repetidas == 0, f"{repetidas} clientes repetidos no mesmo corte"

futuro = gold.where("dias_sem_comprar < 1").count()
assert futuro == 0, f"{futuro} linhas usam compras do dia do corte ou de depois"

fila_com_resposta = gold.where(f"corte = '{CORTE_DA_FILA}' AND comprou_em_7d IS NOT NULL").count()
assert fila_com_resposta == 0, "O corte da fila não pode ter resposta: esse futuro não está na base"

resumo = (
    gold.where("comprou_em_7d IS NOT NULL").agg(F.count("*"), F.countDistinct("corte"), F.avg("comprou_em_7d")).first()
)
print(f"{resumo[0]:,} exemplos em {resumo[1]} semanas | compraram em 7 dias: {resumo[2]:.2%}")
