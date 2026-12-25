"""Testes rápidos, que rodam sem o Databricks."""

import re
from types import SimpleNamespace

import pytest

from regras import FEATURES, NAO_E_PRODUTO, escolher_maiores, escrever_motivo


def cliente(**mudancas):
    base = {
        "grupo": "deve comprar",
        "dias_sem_comprar": 12,
        "intervalo_medio": 30.0,
        "atraso_relativo": 0.4,
        "pedidos_90d": 3,
        "valor_liquido": 1500.0,
    }
    return SimpleNamespace(**(base | mudancas))


def test_modelo_nao_ve_o_futuro():
    respostas = {"comprou_em_7d", "gastou_em_7d"}
    assert not respostas & set(FEATURES)


@pytest.mark.parametrize("codigo", ["POST", "M", "BANK CHARGES", "ADJUST2", "TEST001", "GIFT_0001_20"])
def test_codigos_que_nao_sao_produto(codigo):
    assert re.search(NAO_E_PRODUTO, codigo)


@pytest.mark.parametrize("codigo", ["85123A", "71053", "PADS", "DCGS0058"])
def test_codigos_de_produto(codigo):
    assert not re.search(NAO_E_PRODUTO, codigo)


def test_escolhe_as_maiores_notas_e_desempata_pela_ordem():
    assert list(escolher_maiores([0.1, 0.9, 0.5, 0.9], 3)) == [1, 3, 2]


def test_motivo_de_quem_esta_na_hora():
    motivo = escrever_motivo(cliente(dias_sem_comprar=31, atraso_relativo=1.03))
    assert motivo == "Costuma comprar a cada 30 dias e já faz 31 dias: está na hora."


def test_motivo_de_quem_esta_sumindo():
    motivo = escrever_motivo(cliente(grupo="recuperar", dias_sem_comprar=276, valor_liquido=53283.3))
    assert motivo == "Comprava a cada 30 dias e está há 276 dias sem comprar. Já deixou £ 53.283."


def test_motivo_usa_singular_e_aceita_cliente_sem_ritmo():
    motivo = escrever_motivo(
        cliente(dias_sem_comprar=1, pedidos_90d=1, intervalo_medio=float("nan"), atraso_relativo=float("nan"))
    )
    assert motivo == "Fez 1 pedido em 90 dias. Última compra há 1 dia."
