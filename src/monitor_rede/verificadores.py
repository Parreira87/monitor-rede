"""Verificações de rede. Cada função devolve a medida ou lança ``FalhaVerificacao``."""

from __future__ import annotations

import http.client
import math
import platform
import re
import socket
import ssl
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone

from .modelos import Alvo, Estado, Resultado, Tipo


class FalhaVerificacao(Exception):
    """O alvo não respondeu como esperado."""


@dataclass(frozen=True)
class Medida:
    latencia_ms: float | None
    detalhe: str
    atencao: bool = False


_LATENCIA_PING = re.compile(r"[=<]\s?(\d+(?:[.,]\d+)?)\s?ms", re.IGNORECASE)


def comando_ping(endereco: str, timeout: float, sistema: str) -> list[str]:
    if sistema == "Windows":
        return ["ping", "-n", "1", "-w", str(math.ceil(timeout * 1000)), endereco]
    if sistema == "Darwin":
        return ["ping", "-c", "1", "-W", str(math.ceil(timeout * 1000)), endereco]
    return ["ping", "-c", "1", "-W", str(math.ceil(timeout)), endereco]


def interpretar_ping(saida: str, codigo: int) -> float | None:
    """Extrai a latência da saída do ping, em português ou inglês.

    O ping do Windows devolve código 0 mesmo com "Host de destino inacessível".
    Só uma linha com tempo em ms confirma que houve resposta.
    """
    if codigo != 0:
        return None
    encontrado = _LATENCIA_PING.search(saida)
    return float(encontrado.group(1).replace(",", ".")) if encontrado else None


def verificar_ping(alvo: Alvo) -> Medida:
    comando = comando_ping(alvo.endereco, alvo.timeout, platform.system())
    try:
        processo = subprocess.run(
            comando, capture_output=True, timeout=alvo.timeout + 2, check=False
        )
    except FileNotFoundError:
        raise FalhaVerificacao("comando ping não encontrado neste sistema") from None
    except subprocess.TimeoutExpired:
        raise FalhaVerificacao("tempo esgotado") from None
    latencia = interpretar_ping(
        processo.stdout.decode("utf-8", errors="replace"), processo.returncode
    )
    if latencia is None:
        raise FalhaVerificacao("sem resposta ao ping")
    return Medida(latencia, "respondeu ao ping")


def verificar_tcp(alvo: Alvo) -> Medida:
    inicio = time.perf_counter()
    try:
        with socket.create_connection((alvo.endereco, alvo.porta), timeout=alvo.timeout):
            return Medida(_ms_desde(inicio), f"porta {alvo.porta} aberta")
    except OSError as erro:
        raise FalhaVerificacao(_explicar(erro)) from erro


def verificar_http(alvo: Alvo) -> Medida:
    requisicao = urllib.request.Request(alvo.endereco, headers={"User-Agent": "monitor-rede/1.0"})
    inicio = time.perf_counter()
    try:
        with urllib.request.urlopen(
            requisicao, timeout=alvo.timeout, context=_contexto(alvo)
        ) as resposta:
            status = resposta.status
    except urllib.error.HTTPError as erro:
        status = erro.code
        erro.close()
    except urllib.error.URLError as erro:
        motivo = erro.reason
        texto = _explicar(motivo) if isinstance(motivo, OSError) else str(motivo)
        raise FalhaVerificacao(texto) from erro
    except (OSError, http.client.HTTPException) as erro:
        raise FalhaVerificacao(_explicar(erro)) from erro
    latencia = _ms_desde(inicio)
    if status != alvo.status_esperado:
        raise FalhaVerificacao(f"HTTP {status}, esperado {alvo.status_esperado}")
    return Medida(latencia, f"HTTP {status}")


def verificar_tls(alvo: Alvo) -> Medida:
    contexto = _contexto(alvo)
    inicio = time.perf_counter()
    try:
        with (
            socket.create_connection((alvo.endereco, alvo.porta), timeout=alvo.timeout) as conexao,
            contexto.wrap_socket(conexao, server_hostname=alvo.endereco) as segura,
        ):
            certificado = segura.getpeercert() or {}
            latencia = _ms_desde(inicio)
    except OSError as erro:
        raise FalhaVerificacao(_explicar(erro)) from erro
    vencimento = ssl.cert_time_to_seconds(str(certificado["notAfter"]))
    dias = int((vencimento - time.time()) // 86_400)
    return Medida(latencia, f"certificado vence em {dias} dia(s)", atencao=dias <= alvo.dias_aviso)


Verificador = Callable[[Alvo], Medida]

VERIFICADORES: dict[Tipo, Verificador] = {
    Tipo.PING: verificar_ping,
    Tipo.TCP: verificar_tcp,
    Tipo.HTTP: verificar_http,
    Tipo.TLS: verificar_tls,
}


def verificar(
    alvo: Alvo,
    verificadores: dict[Tipo, Verificador] | None = None,
    pausa: Callable[[float], None] = time.sleep,
) -> Resultado:
    """Verifica um alvo, repetindo antes de declarar falha para evitar alarme falso."""
    funcao = (verificadores or VERIFICADORES)[alvo.tipo]
    motivo = ""
    for tentativa in range(alvo.tentativas):
        if tentativa:
            pausa(0.5)
        try:
            medida = funcao(alvo)
        except FalhaVerificacao as erro:
            motivo = str(erro)
            continue
        lento = medida.latencia_ms is not None and medida.latencia_ms > alvo.limite_ms
        detalhe = medida.detalhe
        if lento:
            detalhe += f", acima do limite de {alvo.limite_ms:g} ms"
        estado = Estado.ATENCAO if lento or medida.atencao else Estado.OK
        return Resultado(alvo, estado, detalhe, _agora(), medida.latencia_ms)
    return Resultado(alvo, Estado.FALHA, motivo, _agora())


def verificar_todos(
    alvos: list[Alvo], trabalhadores: int = 20, funcao: Callable[[Alvo], Resultado] = verificar
) -> list[Resultado]:
    """Verifica em paralelo e devolve na mesma ordem do arquivo."""
    with ThreadPoolExecutor(max_workers=min(trabalhadores, max(1, len(alvos)))) as executor:
        return list(executor.map(funcao, alvos))


def _contexto(alvo: Alvo) -> ssl.SSLContext:
    try:
        return ssl.create_default_context(cafile=alvo.arquivo_ca)
    except (OSError, ssl.SSLError) as erro:
        raise FalhaVerificacao(f"arquivo_ca inválido: {alvo.arquivo_ca}") from erro


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def _ms_desde(inicio: float) -> float:
    return round((time.perf_counter() - inicio) * 1000, 1)


def _explicar(erro: Exception) -> str:
    if isinstance(erro, ssl.SSLCertVerificationError):
        return f"certificado recusado: {erro.verify_message}"
    if isinstance(erro, ssl.SSLError):
        return "falha na negociação TLS"
    if isinstance(erro, socket.gaierror):
        return "nome não encontrado no DNS"
    if isinstance(erro, TimeoutError):
        return "tempo esgotado"
    if isinstance(erro, ConnectionRefusedError):
        return "conexão recusada"
    return str(erro) or type(erro).__name__
