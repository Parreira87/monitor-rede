"""Linha de comando."""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import time
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import __version__, alertas, relatorio
from .configuracao import ErroConfiguracao, carregar
from .historico import Historico
from .modelos import Alvo, Estado
from .verificadores import verificar_todos

SAIDA_OK, SAIDA_FALHA, SAIDA_USO = 0, 1, 2


def _inteiro_positivo(texto: str) -> int:
    try:
        valor = int(texto)
    except ValueError:
        valor = 0
    if valor < 1:
        raise argparse.ArgumentTypeError("informe um número inteiro maior que zero")
    return valor


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="monitor-rede", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    comandos = parser.add_subparsers(dest="comando", required=True)

    verificar = comandos.add_parser("verificar", help="verifica os alvos do arquivo")
    verificar.add_argument("arquivo", type=Path)
    verificar.add_argument("--banco", type=Path, default=Path("monitor-rede.db"))
    verificar.add_argument("--html", type=Path, help="grava a página de situação")
    verificar.add_argument("--json", action="store_true", help="imprime JSON em vez de texto")
    verificar.add_argument(
        "--intervalo", type=_inteiro_positivo, metavar="SEGUNDOS", help="repete até Ctrl+C"
    )

    disponibilidade = comandos.add_parser("disponibilidade", help="resume o histórico")
    disponibilidade.add_argument("--banco", type=Path, default=Path("monitor-rede.db"))
    disponibilidade.add_argument("--dias", type=_inteiro_positivo, default=30)

    limpar = comandos.add_parser("limpar", help="apaga o histórico antigo")
    limpar.add_argument("--banco", type=Path, default=Path("monitor-rede.db"))
    limpar.add_argument("--dias", type=_inteiro_positivo, default=90, help="dias a manter")
    return parser


def main(argumentos: Sequence[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8", errors="replace")
    opcoes = criar_parser().parse_args(argumentos)
    try:
        if opcoes.comando == "verificar":
            return _verificar(opcoes)
        if not opcoes.banco.is_file():
            print(f"Erro: histórico não encontrado: {opcoes.banco}", file=sys.stderr)
            return SAIDA_USO
        if opcoes.comando == "disponibilidade":
            return _disponibilidade(opcoes)
        with Historico(opcoes.banco) as historico:
            print(f"{historico.limpar(opcoes.dias)} registro(s) apagado(s).")
        return SAIDA_OK
    except (ErroConfiguracao, OSError, sqlite3.Error) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return SAIDA_USO
    except KeyboardInterrupt:
        print("\nMonitoramento encerrado.", file=sys.stderr)
        return SAIDA_OK


def _verificar(opcoes: argparse.Namespace) -> int:
    alvos = carregar(opcoes.arquivo)
    with Historico(opcoes.banco) as historico:
        while True:
            codigo = _rodada(alvos, historico, opcoes)
            if opcoes.intervalo is None:
                return codigo
            time.sleep(opcoes.intervalo)


def _rodada(alvos: list[Alvo], historico: Historico, opcoes: argparse.Namespace) -> int:
    resultados = verificar_todos(alvos)
    mudancas = historico.registrar(resultados)
    texto = relatorio.em_json(resultados) if opcoes.json else relatorio.em_texto(resultados)
    print(texto, flush=True)
    if opcoes.html:
        desde = datetime.now(timezone.utc) - timedelta(days=30)
        pagina = relatorio.em_html(resultados, historico.disponibilidade(desde))
        opcoes.html.write_text(pagina, encoding="utf-8")
    webhook = os.environ.get("MONITOR_REDE_WEBHOOK")
    if webhook:
        try:
            alertas.enviar(webhook, mudancas)
        except alertas.ErroAlerta as erro:
            print(f"Aviso: alerta não enviado: {erro}", file=sys.stderr)
    return SAIDA_FALHA if any(r.estado is Estado.FALHA for r in resultados) else SAIDA_OK


def _disponibilidade(opcoes: argparse.Namespace) -> int:
    with Historico(opcoes.banco) as historico:
        itens = historico.disponibilidade(datetime.now(timezone.utc) - timedelta(days=opcoes.dias))
    if not itens:
        print("Sem verificações no período.")
        return SAIDA_OK
    largura = max(len(item.alvo) for item in itens)
    for item in itens:
        media = "-" if item.latencia_media is None else f"{item.latencia_media:.1f} ms"
        print(
            f"{item.alvo:<{largura}}  {item.percentual:6.2f}%  média {media:>9}"
            f"  {item.verificacoes} verificações"
        )
    return SAIDA_OK
