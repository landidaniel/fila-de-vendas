"""A trava precisa barrar o perigoso sem atrapalhar o trabalho normal."""

import pytest
from trava import motivo_do_bloqueio


@pytest.mark.parametrize(
    "comando",
    [
        "DROP TABLE vendas",
        "DELETE FROM vendas",
        "databricks bundle destroy",
        "databricks bundle deploy --target prod",
        "git push --force",
        "rm -rf src",
    ],
)
def test_bloqueia(comando):
    assert motivo_do_bloqueio(comando)


@pytest.mark.parametrize(
    "comando",
    [
        "SELECT * FROM vendas",
        "DELETE FROM vendas WHERE pedido = '1'",
        "databricks bundle deploy --target dev",
        "git push",
    ],
)
def test_deixa_passar(comando):
    assert motivo_do_bloqueio(comando) is None
