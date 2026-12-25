# Fila de vendas

[![testes](https://github.com/landidaniel/fila-de-vendas/actions/workflows/testes.yml/badge.svg)](https://github.com/landidaniel/fila-de-vendas/actions/workflows/testes.yml)

Temos muitos clientes, mas o time só consegue ligar para 200 por semana. O sistema olha o histórico de compras de cada um e entrega uma lista com os 200 para ligar, explicando o motivo de cada ligação. Nos testes com 12 semanas passadas, de cada 200 clientes escolhidos, **81 compraram na semana**, contra 72 escolhendo quem mais pediu e 14 escolhendo sem critério.

![Página do dashboard com a lista de clientes para ligar na semana](docs/imagens/fila-da-semana.png)

Projeto de portfólio feito no Databricks, com mais de 1 milhão de linhas de vendas reais de uma loja online britânica (2009 a 2011). O time de vendas e o limite de 200 ligações são um cenário criado para o projeto.

## Resultado

Média de 12 semanas que não participaram da escolha do modelo. Em cada semana, cada método escolhe 200 clientes:

| Para quem ligar | Compradores | Vendas na semana |
|---|---:|---:|
| **Modelo (regressão logística)** | **81,4** | £ 95,6 mil |
| Quem mais pediu em 90 dias | 72,1 | £ 88,2 mil |
| Quem mais gastou em 180 dias | 59,5 | **£ 98,8 mil** |
| Quem comprou há pouco tempo | 22,7 | £ 21,5 mil |
| Sem critério | 13,6 | £ 8,1 mil |
| Quem parou de comprar | 1,1 | £ 0,3 mil |

- **Em compradores, o modelo ganha:** são 9,3 a mais por semana que a melhor regra simples (intervalo de 95%: 7,3 a 11,4).
- **Em dinheiro, ele não ganha:** a regra "quem mais gastou" vende £ 3,2 mil a mais por semana, mas a diferença cabe na margem de erro (de £ 7,7 mil a menos a £ 1,0 mil a mais para o modelo).

O modelo foi treinado para responder "quem vai comprar?", e não "quem vai gastar mais?". Se o objetivo fosse só faturamento, o valor do pedido teria de entrar na conta.

## Como funciona

```mermaid
flowchart LR
    A[Arquivos originais] --> B[bronze<br/>como chegou]
    B --> C[silver<br/>limpa e classificada]
    C --> D[gold<br/>pedidos e clientes]
    D --> E[features<br/>uma foto por semana]
    E --> F[modelo<br/>MLflow]
    F --> G[fila<br/>200 clientes]
    D --> H[dashboard]
    G --> H
    D --> I[chat com Genie]
    G --> I
```

As seis etapas, da bronze à fila, rodam em um único job. Cada uma tem testes que param tudo se algo der errado.

| Etapa | O que faz |
|---|---|
| [`01_bronze.py`](src/01_bronze.py) | junta os arquivos e registra a origem de cada linha |
| [`02_silver_vendas.py`](src/02_silver_vendas.py) | tira a repetição e separa vendas, cancelamentos e ajustes |
| [`03_gold.py`](src/03_gold.py) | cria uma linha por pedido e uma por cliente |
| [`04_features.py`](src/04_features.py) | descreve cada cliente em 77 semanas, só com o que se sabia até ali |
| [`05_modelo.py`](src/05_modelo.py) | compara regras e modelos no tempo e registra o escolhido |
| [`06_fila.py`](src/06_fila.py) | monta a lista da semana, com o motivo de cada ligação |

As regras que não dependem do Databricks ficam em [`regras.py`](src/regras.py) e são testadas no GitHub a cada `push`. Um dos testes garante que nenhuma informação do futuro entra no modelo.

## Decisões que mudaram o resultado

**Vendas contadas duas vezes.** As duas abas do arquivo original repetem os dias 1 a 9 de dezembro de 2010. São 1.088 pedidos e £ 377 mil que inflariam o faturamento.

**Compra que não foi compra.** Um cliente comprou £ 168 mil e cancelou tudo 12 minutos depois. Sem descontar cancelamentos, ele seria o 8º melhor cliente da loja.

**Sem olhar o futuro.** Cada semana usa só o que aconteceu antes dela. Os totais por cliente, que resumem a base inteira, ficam fora do treino.

**Escolha e nota em semanas diferentes.** Doze semanas servem para escolher o método, e outras doze, só para dar a nota. Os dois modelos empataram na escolha, e ficou o mais simples.

**Vagas para quem está sumindo.** A fila tem 180 clientes com mais chance de comprar e 20 que compravam com regularidade e pararam. As 20 vagas são uma decisão de negócio e não foram avaliadas no teste acima, que usa os 200 maiores do modelo.

## Perguntar em português

O projeto também tem um chat, feito com o Genie do Databricks, para quem não escreve SQL. Ele consulta só quatro tabelas e segue regras escritas em [`genie.yml`](resources/genie.yml), como nunca dizer que a ligação causou a venda. Um dos testes feitos:

> **Quantas vendas as ligações vão gerar?**
>
> "A base de dados mostra a chance de cada cliente comprar (com ou sem ligação), mas não dá para saber quantas vendas as ligações vão gerar. [...] seria necessário um teste A/B."

As respostas podem variar de uma vez para outra, então vale conferir os números importantes.

## Limites

- **O modelo prevê a compra, e não o efeito da ligação.** Muitos desses clientes comprariam de qualquer jeito.
- **Os dados terminam em dezembro de 2011.** O "hoje" do projeto é 10/12/2011, e não dá para conferir a última fila.
- **23% das linhas não têm código de cliente.** Elas ficam fora da fila.
- **A margem de erro vem de só 12 semanas,** todas entre setembro e o começo de dezembro, a época mais forte da loja.

## Próximo passo: provar que a ligação funciona

Um teste A/B responderia quanto a ligação realmente gera:

1. Sortear os 200 da fila em dois grupos de 100.
2. Ligar só para o primeiro grupo.
3. Comparar quantos compraram em cada um.

Com cerca de 37% de compradores esperados, seriam necessárias umas 4 semanas para perceber um aumento de 10 pontos percentuais (95% de confiança e 80% de poder). Um efeito menor pediria mais tempo.

## Visão geral da loja

![Dashboard com clientes, pedidos, vendas por mês e tempo sem comprar](docs/imagens/visao-geral.png)

## Como rodar

Você precisa de uma conta no Databricks (o Free Edition basta), da CLI do Databricks e do `uv`.

1. Em `databricks.yml`, troque o `host` pelo endereço do seu workspace.
2. No SQL Editor, crie o catálogo:
   ```sql
   CREATE CATALOG IF NOT EXISTS fila_de_vendas_dev;
   ```
3. Baixe os dados e prepare os arquivos:
   ```bash
   uv sync
   mkdir -p data
   curl -L --fail -o data/online_retail_ii.zip "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
   unzip data/online_retail_ii.zip -d data
   uv run python scripts/preparar_arquivos.py
   ```
4. Publique, envie os arquivos e rode:
   ```bash
   databricks auth login --host https://SEU-WORKSPACE.cloud.databricks.com --profile fila-de-vendas
   databricks bundle deploy --target dev --profile fila-de-vendas
   databricks fs cp data/parquet dbfs:/Volumes/fila_de_vendas_dev/bronze/arquivos --recursive --overwrite --profile fila-de-vendas
   databricks bundle run pipeline --target dev --profile fila-de-vendas
   ```

## Créditos

- **Dados:** Chen, D. (2012). [Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii). UCI Machine Learning Repository. Licença CC BY 4.0.
- **Inspiração:** a pergunta e a estrutura em camadas vêm do projeto [Rota do Perfume](https://github.com/lvgalvao/projeto-dados-ia-databricks), de Luciano Filho, da Jornada de Dados. Os dados, o código e a avaliação deste repositório são próprios.
- **Ferramentas:** código desenvolvido com apoio do Claude Code.

O código deste repositório usa a licença [MIT](LICENSE). Os dados seguem a licença deles, citada acima.
