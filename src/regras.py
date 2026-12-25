"""Regras do projeto que não dependem do Databricks, para poderem ser testadas no GitHub."""

import numpy as np

# Códigos que não são produto: frete, taxas, descontos, ajustes, testes e vales.
NAO_E_PRODUTO = r"^(POST|DOT|M|C2|C3|D|S|B|BANK CHARGES|ADJUST2?|AMAZONFEE|CRUK|TEST\d+|GIFT.*)$"

# O que o modelo pode ver. Nada aqui pode vir de depois do corte.
FEATURES = [
    "dias_sem_comprar",
    "dias_de_casa",
    "pedidos_total",
    "dias_com_compra",
    "pedidos_30d",
    "pedidos_90d",
    "pedidos_180d",
    "valor_180d",
    "ticket_medio",
    "produtos_por_pedido",
    "cancelado_180d",
    "intervalo_medio",
    "atraso_relativo",
]


def escolher_maiores(nota, quantos):
    """Devolve as posições das maiores notas. No empate, fica quem veio primeiro."""
    return np.argsort(-np.asarray(nota, dtype=float), kind="stable")[:quantos]


def contar(numero, singular, plural):
    return f"{int(numero)} {singular if int(numero) == 1 else plural}"


def escrever_motivo(cliente):
    """Resume o comportamento do cliente em uma frase para o vendedor."""
    faz = contar(cliente.dias_sem_comprar, "dia", "dias")
    if cliente.grupo == "recuperar":
        ritmo = contar(round(cliente.intervalo_medio), "dia", "dias")
        valor = f"{cliente.valor_liquido:,.0f}".replace(",", ".")
        return f"Comprava a cada {ritmo} e está há {faz} sem comprar. Já deixou £ {valor}."
    if 0.8 <= cliente.atraso_relativo <= 2:
        ritmo = contar(round(cliente.intervalo_medio), "dia", "dias")
        return f"Costuma comprar a cada {ritmo} e já faz {faz}: está na hora."
    pedidos = contar(cliente.pedidos_90d, "pedido", "pedidos")
    return f"Fez {pedidos} em 90 dias. Última compra há {faz}."
