"""Leitura e validação do arquivo de alvos."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .modelos import Alvo, Tipo

# Precisa começar por letra ou número: impede que um endereço como "-f" seja
# interpretado como opção pelo comando ping.
_HOST = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9._:-]{0,252})")

_CAMPOS = {
    "nome", "tipo", "endereco", "porta", "timeout", "tentativas",
    "limite_ms", "dias_aviso", "status_esperado", "arquivo_ca",
}  # fmt: skip


class ErroConfiguracao(ValueError):
    """Arquivo de alvos ausente ou inválido."""


def carregar(caminho: Path) -> list[Alvo]:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8-sig"))
    except OSError as erro:
        raise ErroConfiguracao(f"não foi possível ler {caminho}: {erro.strerror}") from erro
    except UnicodeDecodeError as erro:
        raise ErroConfiguracao(f"{caminho} precisa estar em UTF-8") from erro
    except json.JSONDecodeError as erro:
        raise ErroConfiguracao(f"JSON inválido na linha {erro.lineno}: {erro.msg}") from erro

    itens = dados.get("alvos") if isinstance(dados, dict) else None
    if not isinstance(itens, list) or not itens:
        raise ErroConfiguracao('o arquivo precisa ter uma lista "alvos" com ao menos um item')

    alvos = [_ler_alvo(item, posicao) for posicao, item in enumerate(itens, start=1)]
    nomes = [alvo.nome for alvo in alvos]
    repetidos = sorted({nome for nome in nomes if nomes.count(nome) > 1})
    if repetidos:
        raise ErroConfiguracao(f"nomes repetidos: {', '.join(repetidos)}")
    return alvos


def _ler_alvo(item: Any, posicao: int) -> Alvo:
    onde = f"alvo {posicao}"
    if not isinstance(item, dict):
        raise ErroConfiguracao(f"{onde}: esperado um objeto")
    desconhecidos = sorted(set(item) - _CAMPOS)
    if desconhecidos:
        raise ErroConfiguracao(f"{onde}: campo desconhecido: {', '.join(desconhecidos)}")

    nome = _texto(item, "nome", onde)
    onde = f"alvo {posicao} ({nome})"
    try:
        tipo = Tipo(item.get("tipo"))
    except ValueError:
        aceitos = ", ".join(t.value for t in Tipo)
        raise ErroConfiguracao(f"{onde}: tipo deve ser um destes: {aceitos}") from None

    endereco = _texto(item, "endereco", onde)
    if tipo is Tipo.HTTP:
        try:
            partes = urlsplit(endereco)
            valido = partes.scheme in {"http", "https"} and bool(partes.hostname)
        except ValueError:
            valido = False
        if not valido:
            raise ErroConfiguracao(f"{onde}: endereço deve começar com http:// ou https://")
    elif not _HOST.fullmatch(endereco):
        raise ErroConfiguracao(f"{onde}: endereço inválido")

    porta = 0
    if tipo in {Tipo.TCP, Tipo.TLS}:
        porta = int(_numero(item, "porta", 443 if tipo is Tipo.TLS else 0, 1, 65535, onde, True))

    arquivo_ca = item.get("arquivo_ca")
    if arquivo_ca is not None and not isinstance(arquivo_ca, str):
        raise ErroConfiguracao(f"{onde}: arquivo_ca deve ser texto")

    return Alvo(
        nome=nome,
        tipo=tipo,
        endereco=endereco,
        porta=porta,
        timeout=_numero(item, "timeout", 3.0, 0.1, 60, onde),
        tentativas=int(_numero(item, "tentativas", 2, 1, 10, onde, True)),
        limite_ms=_numero(item, "limite_ms", 500.0, 1, 60_000, onde),
        dias_aviso=int(_numero(item, "dias_aviso", 21, 0, 3650, onde, True)),
        status_esperado=int(_numero(item, "status_esperado", 200, 100, 599, onde, True)),
        arquivo_ca=arquivo_ca,
    )


def _texto(item: dict[str, Any], campo: str, onde: str) -> str:
    valor = item.get(campo)
    if not isinstance(valor, str) or not valor.strip():
        raise ErroConfiguracao(f'{onde}: "{campo}" é obrigatório')
    return valor.strip()


def _numero(
    item: dict[str, Any],
    campo: str,
    padrao: float,
    minimo: float,
    maximo: float,
    onde: str,
    inteiro: bool = False,
) -> float:
    valor = item.get(campo, padrao)
    tipos = (int,) if inteiro else (int, float)
    if isinstance(valor, bool) or not isinstance(valor, tipos) or not minimo <= valor <= maximo:
        especie = "número inteiro" if inteiro else "número"
        raise ErroConfiguracao(f'{onde}: "{campo}" deve ser {especie} de {minimo} a {maximo}')
    return valor
