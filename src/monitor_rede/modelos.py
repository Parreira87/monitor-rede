"""Tipos do domínio. Este módulo não faz entrada nem saída."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class Estado(str, Enum):
    OK = "OK"
    ATENCAO = "ATENCAO"
    FALHA = "FALHA"


class Tipo(str, Enum):
    PING = "ping"
    TCP = "tcp"
    HTTP = "http"
    TLS = "tls"


@dataclass(frozen=True)
class Alvo:
    nome: str
    tipo: Tipo
    endereco: str
    porta: int = 0
    timeout: float = 3.0
    tentativas: int = 2
    limite_ms: float = 500.0
    dias_aviso: int = 21
    status_esperado: int = 200
    arquivo_ca: str | None = None

    @property
    def destino(self) -> str:
        return f"{self.endereco}:{self.porta}" if self.porta else self.endereco


@dataclass(frozen=True)
class Resultado:
    alvo: Alvo
    estado: Estado
    detalhe: str
    momento: datetime
    latencia_ms: float | None = None


@dataclass(frozen=True)
class Mudanca:
    """Troca de estado de um alvo entre duas rodadas."""

    anterior: Estado | None
    resultado: Resultado
