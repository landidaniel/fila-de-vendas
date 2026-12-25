"""Bloqueia comandos perigosos antes de o Claude Code executar."""

import json
import re
import sys

REGRAS = [
    (r"\bdrop\s+(table|view|materialized\s+view|schema|database|catalog|volume)\b", "DROP apaga dados"),
    (r"\btruncate\s+table\b", "TRUNCATE esvazia a tabela"),
    (r"\bdelete\s+from\b(?![^;]*\bwhere\b)", "DELETE sem WHERE apaga tudo"),
    (r"\bbundle\s+destroy\b", "destroy remove o projeto do Databricks"),
    (r"\bbundle\s+(deploy|run)\b[^;&|]*(-t|--target)[\s=]+prod\b", "prod só com você no comando"),
    (r"\bgit\s+push\b[^;&|]*(\s-f\b|--force)", "push forçado reescreve o histórico"),
    (r"\brm\s+-(rf|fr)\b", "rm -rf apaga sem volta"),
]


def motivo_do_bloqueio(texto):
    texto = re.sub(r"\s+", " ", texto)
    for padrao, motivo in REGRAS:
        if re.search(padrao, texto, re.IGNORECASE):
            return motivo
    return None


def textos(valor):
    """Junta todos os textos do pedido, em qualquer nível."""
    if isinstance(valor, str):
        return valor
    if isinstance(valor, dict):
        valor = list(valor.values())
    if isinstance(valor, list):
        return "\n".join(textos(item) for item in valor)
    return ""


if __name__ == "__main__":
    try:
        pedido = json.load(sys.stdin)
        motivo = motivo_do_bloqueio(textos(pedido.get("tool_input", {})))
    except Exception as erro:  # noqa: BLE001 (na dúvida, bloqueia)
        motivo = f"a trava falhou ({erro})"
    if motivo:
        print(f"BLOQUEADO: {motivo}", file=sys.stderr)
        sys.exit(2)  # 2 = o Claude Code não executa
