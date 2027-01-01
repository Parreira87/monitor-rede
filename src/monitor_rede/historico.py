"""Histórico das verificações em SQLite."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import TracebackType

from .modelos import Estado, Mudanca, Resultado

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS verificacao (
    id          INTEGER PRIMARY KEY,
    alvo        TEXT NOT NULL,
    estado      TEXT NOT NULL,
    latencia_ms REAL,
    detalhe     TEXT NOT NULL,
    momento     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_verificacao_alvo ON verificacao (alvo, id);
CREATE INDEX IF NOT EXISTS ix_verificacao_momento ON verificacao (momento);
"""


@dataclass(frozen=True)
class Disponibilidade:
    alvo: str
    verificacoes: int
    percentual: float
    latencia_media: float | None


class Historico:
    def __init__(self, caminho: Path | str) -> None:
        self._banco = sqlite3.connect(str(caminho), timeout=10)
        self._banco.executescript(_ESQUEMA)

    def __enter__(self) -> Historico:
        return self

    def __exit__(
        self,
        tipo: type[BaseException] | None,
        erro: BaseException | None,
        rastro: TracebackType | None,
    ) -> None:
        self._banco.close()

    def registrar(self, resultados: Iterable[Resultado]) -> list[Mudanca]:
        """Grava a rodada em uma transação e devolve só os alvos que mudaram de estado."""
        mudancas = []
        with self._banco:
            for resultado in resultados:
                anterior = self._ultimo_estado(resultado.alvo.nome)
                novo_com_problema = anterior is None and resultado.estado is not Estado.OK
                if novo_com_problema or (anterior and anterior is not resultado.estado):
                    mudancas.append(Mudanca(anterior, resultado))
                self._banco.execute(
                    "INSERT INTO verificacao (alvo, estado, latencia_ms, detalhe, momento)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (
                        resultado.alvo.nome,
                        resultado.estado.value,
                        resultado.latencia_ms,
                        resultado.detalhe,
                        _iso(resultado.momento),
                    ),
                )
        return mudancas

    def disponibilidade(self, desde: datetime) -> list[Disponibilidade]:
        """ATENCAO conta como disponível: o serviço respondeu, ainda que devagar."""
        linhas = self._banco.execute(
            "SELECT alvo, COUNT(*), 100.0 * SUM(estado <> 'FALHA') / COUNT(*), AVG(latencia_ms)"
            " FROM verificacao WHERE momento >= ? GROUP BY alvo ORDER BY 3, alvo",
            (_iso(desde),),
        )
        return [Disponibilidade(*linha) for linha in linhas]

    def limpar(self, dias: int) -> int:
        limite = datetime.now(timezone.utc) - timedelta(days=dias)
        with self._banco:
            cursor = self._banco.execute(
                "DELETE FROM verificacao WHERE momento < ?", (_iso(limite),)
            )
        return cursor.rowcount

    def _ultimo_estado(self, alvo: str) -> Estado | None:
        linha = self._banco.execute(
            "SELECT estado FROM verificacao WHERE alvo = ? ORDER BY id DESC LIMIT 1", (alvo,)
        ).fetchone()
        return Estado(linha[0]) if linha else None


def _iso(momento: datetime) -> str:
    return momento.astimezone(timezone.utc).isoformat(timespec="seconds")
