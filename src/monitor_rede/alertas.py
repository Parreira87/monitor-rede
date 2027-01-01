"""Envio de alertas para um webhook (Slack, Discord ou compatível)."""

from __future__ import annotations

import http.client
import json
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .modelos import Estado, Mudanca


class ErroAlerta(RuntimeError):
    """O webhook não aceitou o alerta."""


def montar_mensagem(mudancas: list[Mudanca]) -> str:
    linhas = []
    for mudanca in mudancas:
        resultado = mudanca.resultado
        titulo = "RECUPERADO" if resultado.estado is Estado.OK else resultado.estado.value
        linhas.append(
            f"[{titulo}] {resultado.alvo.nome} ({resultado.alvo.destino}): {resultado.detalhe}"
        )
    return "\n".join(linhas)


def enviar(url: str, mudancas: list[Mudanca], timeout: float = 10.0) -> None:
    if not mudancas:
        return
    try:
        partes = urlsplit(url)
        host = partes.hostname or ""
    except ValueError:
        raise ErroAlerta("endereço de webhook inválido") from None
    if partes.scheme not in {"http", "https"} or not host:
        raise ErroAlerta("endereço de webhook inválido")

    discord = host == "discord.com" or host.endswith(".discord.com")
    texto = montar_mensagem(mudancas)
    corpo = {"content": texto[:2000]} if discord else {"text": texto}
    requisicao = urllib.request.Request(
        url,
        data=json.dumps(corpo).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "monitor-rede/1.0"},
        method="POST",
    )
    # A URL do webhook contém um segredo: ela nunca entra na mensagem de erro.
    try:
        with urllib.request.urlopen(requisicao, timeout=timeout):
            pass
    except urllib.error.HTTPError as erro:
        codigo = erro.code
        erro.close()
        raise ErroAlerta(f"webhook respondeu HTTP {codigo}") from None
    except (OSError, http.client.HTTPException) as erro:
        raise ErroAlerta(f"webhook inacessível ({type(erro).__name__})") from None
