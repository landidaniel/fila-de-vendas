# Databricks notebook source
# Modelo: compara regras simples e modelos em semanas que eles nunca viram, e registra o escolhido.
import mlflow
import numpy as np
import pandas as pd
from databricks.sdk import WorkspaceClient
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

dbutils.widgets.text("catalog", "fila_de_vendas_dev")
catalog = dbutils.widgets.get("catalog")

LIGACOES = 200          # quantos clientes o time consegue ligar por semana
SEMANAS_ESCOLHA = 12    # semanas para escolher o método
SEMANAS_TESTE = 12      # semanas finais, usadas só para a nota
RETREINO = 4            # treina de novo a cada 4 semanas
NOME_DO_MODELO = f"{catalog}.gold.propensao_compra"

FEATURES = [
    "dias_sem_comprar", "dias_de_casa", "pedidos_total", "dias_com_compra",
    "pedidos_30d", "pedidos_90d", "pedidos_180d", "valor_180d", "ticket_medio",
    "produtos_por_pedido", "cancelado_180d", "intervalo_medio", "atraso_relativo",
]

# COMMAND ----------

dados = spark.table(f"{catalog}.gold.features").where("comprou_em_7d IS NOT NULL").toPandas()
dados["corte"] = pd.to_datetime(dados["corte"])
dados[FEATURES] = dados[FEATURES].astype("float64")
dados = dados.sort_values(["corte", "codigo_cliente"]).reset_index(drop=True)

semanas = sorted(dados["corte"].unique())
semanas_teste = semanas[-SEMANAS_TESTE:]
semanas_escolha = semanas[-(SEMANAS_TESTE + SEMANAS_ESCOLHA):-SEMANAS_TESTE]

# COMMAND ----------

# O que um vendedor faria sem modelo: ordenar a planilha por uma coluna.
REGRAS = {
    "regra: comprou há pouco tempo": lambda d: -d["dias_sem_comprar"],
    "regra: parou de comprar": lambda d: d["dias_sem_comprar"],
    "regra: mais pedidos em 90 dias": lambda d: d["pedidos_90d"] + d["pedidos_180d"] / 1000,
    "regra: maior valor em 180 dias": lambda d: d["valor_180d"],
}


def criar_modelos():
    return {
        "modelo: regressão logística": make_pipeline(
            SimpleImputer(strategy="median", add_indicator=True),
            FunctionTransformer(np.log1p),
            StandardScaler(),
            LogisticRegression(max_iter=500),
        ),
        "modelo: árvores": HistGradientBoostingClassifier(
            max_iter=150, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=200, random_state=42
        ),
    }


def avaliar(semana, nota):
    """Pega as 200 maiores notas da semana e vê quantos compraram e quanto gastaram."""
    comprou = semana["comprou_em_7d"].to_numpy()
    escolhidos = np.argsort(-np.asarray(nota, dtype=float), kind="stable")[:LIGACOES]
    return {
        "acertos": int(comprou[escolhidos].sum()),
        "vendas": semana["gastou_em_7d"].to_numpy()[escolhidos].sum(),
        "auc": roc_auc_score(comprou, nota),
    }


def testar_no_tempo(lista_de_semanas, fase):
    """Treina só com o passado e mede nas semanas seguintes, como na vida real."""
    linhas = []
    for inicio in range(0, len(lista_de_semanas), RETREINO):
        bloco = lista_de_semanas[inicio:inicio + RETREINO]
        passado = dados[dados["corte"] < bloco[0]]
        modelos = criar_modelos()
        for modelo in modelos.values():
            modelo.fit(passado[FEATURES], passado["comprou_em_7d"])

        for corte in bloco:
            semana = dados[dados["corte"] == corte]
            notas = {nome: regra(semana) for nome, regra in REGRAS.items()}
            notas |= {nome: m.predict_proba(semana[FEATURES])[:, 1] for nome, m in modelos.items()}
            for metodo, nota in notas.items():
                linhas.append({"fase": fase, "corte": corte, "metodo": metodo, **avaliar(semana, nota)})
            linhas.append({
                "fase": fase, "corte": corte, "metodo": "às cegas",
                "acertos": LIGACOES * semana["comprou_em_7d"].mean(),
                "vendas": LIGACOES * semana["gastou_em_7d"].mean(), "auc": 0.5,
            })
    return pd.DataFrame(linhas)


# COMMAND ----------

# 1. Escolher o melhor modelo e a melhor regra ANTES de olhar o teste.
escolha = testar_no_tempo(semanas_escolha, "escolha")
media_escolha = escolha.groupby("metodo")["acertos"].mean().round(2)
melhor_modelo = media_escolha[list(criar_modelos())].idxmax()  # no empate, fica o primeiro, que é o mais simples
melhor_regra = media_escolha[list(REGRAS)].idxmax()

# 2. Dar a nota nas 12 semanas finais, que não participaram da escolha.
teste = testar_no_tempo(semanas_teste, "teste")
resumo = teste.groupby("metodo")[["acertos", "vendas", "auc"]].mean().sort_values("acertos", ascending=False)

# 3. A vantagem sobre a melhor regra, com margem de erro (reamostra as semanas).
def medir_vantagem(coluna, regra):
    por_semana = teste.pivot(index="corte", columns="metodo", values=coluna)
    diferenca = (por_semana[melhor_modelo] - por_semana[regra]).to_numpy()
    sorteios = np.random.default_rng(42).choice(diferenca, size=(10_000, len(diferenca))).mean(axis=1)
    minimo, maximo = np.percentile(sorteios, [2.5, 97.5])
    return diferenca.mean(), minimo, maximo


# Em dinheiro, o adversário é outro: a regra que mais vendeu nas semanas de escolha.
melhor_regra_vendas = escolha.groupby("metodo")["vendas"].mean()[list(REGRAS)].idxmax()
vantagem, margem_min, margem_max = medir_vantagem("acertos", melhor_regra)
vantagem_vendas, vendas_min, vendas_max = medir_vantagem("vendas", melhor_regra_vendas)

print(f"Escolhidos: {melhor_modelo} | {melhor_regra}\n")
print(resumo.round(3).to_string())
print(f"\nCompradores a mais que '{melhor_regra}': {vantagem:.1f} (entre {margem_min:.1f} e {margem_max:.1f})")
print(f"Vendas a mais que '{melhor_regra_vendas}': £ {vantagem_vendas:,.0f} (entre {vendas_min:,.0f} e {vendas_max:,.0f})")

# COMMAND ----------

# Testes: um modelo que não ganha da regra simples não vai para o catálogo.
auc = resumo.loc[melhor_modelo, "auc"]
assert margem_min > 0, "O modelo não ganhou da regra simples com segurança"
assert auc < 0.95, f"AUC de {auc:.3f} é bom demais: procure vazamento de dados"

# COMMAND ----------

resultado = pd.concat([escolha, teste], ignore_index=True)
resultado["corte"] = resultado["corte"].dt.date
resultado["acertos"] = resultado["acertos"].astype(float)
spark.createDataFrame(resultado).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(
    f"{catalog}.gold.avaliacao_semanal"
)

# COMMAND ----------

# Treina o escolhido com todas as semanas, registra no MLflow e guarda no Unity Catalog.
final = criar_modelos()[melhor_modelo]
final.fit(dados[FEATURES], dados["comprou_em_7d"])

usuario = spark.sql("SELECT current_user()").first()[0]
pasta = f"/Users/{usuario}/fila_de_vendas"
WorkspaceClient().workspace.mkdirs(pasta)

mlflow.set_registry_uri("databricks-uc")
mlflow.set_experiment(f"{pasta}/propensao_compra_{catalog}")

exemplo = dados[FEATURES].head(5)
with mlflow.start_run(run_name=melhor_modelo):
    mlflow.log_params({
        "metodo": melhor_modelo, "regra_comparada": melhor_regra, "ligacoes": LIGACOES,
        "semanas_teste": SEMANAS_TESTE, "exemplos": len(dados),
    })
    mlflow.log_metrics({
        "acertos_modelo": resumo.loc[melhor_modelo, "acertos"],
        "acertos_regra": resumo.loc[melhor_regra, "acertos"],
        "acertos_as_cegas": resumo.loc["às cegas", "acertos"],
        "vantagem_min": margem_min, "vantagem_max": margem_max, "auc": auc,
        "vendas_modelo": resumo.loc[melhor_modelo, "vendas"],
        "vendas_regra": resumo.loc[melhor_regra_vendas, "vendas"],
        "vantagem_vendas_min": vendas_min, "vantagem_vendas_max": vendas_max,
    })
    registrado = mlflow.sklearn.log_model(
        final,
        artifact_path="modelo",
        signature=mlflow.models.infer_signature(exemplo, final.predict_proba(exemplo)[:, 1]),
        registered_model_name=NOME_DO_MODELO,
    )

versao = registrado.registered_model_version
mlflow.MlflowClient().set_registered_model_alias(NOME_DO_MODELO, "prod", versao)
print(f"{NOME_DO_MODELO} versão {versao} registrada como @prod")
