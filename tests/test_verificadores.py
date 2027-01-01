import shutil
import socket
import ssl
import subprocess
import threading
from dataclasses import replace

import pytest

from monitor_rede.modelos import Alvo, Estado, Tipo
from monitor_rede.verificadores import (
    FalhaVerificacao,
    Medida,
    comando_ping,
    interpretar_ping,
    verificar,
    verificar_todos,
)

ALVO = Alvo("Teste", Tipo.TCP, "127.0.0.1", 1, timeout=2, tentativas=1, limite_ms=5000)


def porta_livre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.parametrize(
    ("saida", "codigo", "esperado"),
    [
        ("64 bytes from 1.1.1.1: icmp_seq=1 ttl=57 time=12.4 ms", 0, 12.4),
        ("Resposta de 1.1.1.1: bytes=32 tempo=9ms TTL=57", 0, 9.0),
        ("Resposta de 127.0.0.1: bytes=32 tempo<1ms TTL=128", 0, 1.0),
        ("Resposta de 10.0.0.2: Host de destino inacessível.", 0, None),
        ("Request timed out.", 1, None),
    ],
)
def test_interpreta_ping_windows_e_linux(saida, codigo, esperado):
    assert interpretar_ping(saida, codigo) == esperado


def test_comando_ping_usa_a_unidade_de_cada_sistema():
    assert comando_ping("a", 1.5, "Windows")[-2] == "1500"
    assert comando_ping("a", 1.5, "Linux")[-2] == "2"


def test_tcp_aberto_e_fechado(servidor):
    aberto = replace(ALVO, porta=servidor.server_port)
    assert verificar(aberto).estado is Estado.OK
    fechado = verificar(replace(ALVO, porta=porta_livre()))
    assert fechado.estado is Estado.FALHA
    assert fechado.latencia_ms is None


def test_http_compara_o_status(servidor):
    base = f"http://127.0.0.1:{servidor.server_port}"
    alvo = replace(ALVO, tipo=Tipo.HTTP, porta=0, endereco=base + "/")
    assert verificar(alvo).estado is Estado.OK
    ruim = replace(alvo, endereco=base + "/erro")
    assert verificar(ruim).detalhe == "HTTP 503, esperado 200"
    assert verificar(replace(ruim, status_esperado=503)).estado is Estado.OK


def test_resposta_lenta_vira_atencao():
    resultado = verificar(ALVO, {Tipo.TCP: lambda _: Medida(9000.0, "ok")})
    assert resultado.estado is Estado.ATENCAO
    assert "acima do limite" in resultado.detalhe


def test_repete_antes_de_declarar_falha():
    chamadas = []

    def instavel(_):
        chamadas.append(1)
        if len(chamadas) < 3:
            raise FalhaVerificacao("instável")
        return Medida(1.0, "ok")

    resultado = verificar(replace(ALVO, tentativas=3), {Tipo.TCP: instavel}, lambda _: None)
    assert resultado.estado is Estado.OK
    assert len(chamadas) == 3


def test_verificar_todos_mantem_a_ordem():
    alvos = [replace(ALVO, nome=str(n)) for n in range(30)]
    resultados = verificar_todos(
        alvos, funcao=lambda a: verificar(a, {Tipo.TCP: lambda _: Medida(1.0, "ok")})
    )
    assert [r.alvo.nome for r in resultados] == [a.nome for a in alvos]


@pytest.mark.skipif(shutil.which("openssl") is None, reason="precisa do openssl")
def test_tls_le_o_vencimento_e_recusa_certificado_desconhecido(tmp_path):
    chave, cert = tmp_path / "k.pem", tmp_path / "c.pem"
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "10",
         "-keyout", str(chave), "-out", str(cert), "-subj", "/CN=localhost",
         "-addext", "subjectAltName=DNS:localhost"],
        check=True, capture_output=True,
    )  # fmt: skip
    contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    contexto.load_cert_chain(cert, chave)
    escuta = socket.create_server(("127.0.0.1", 0))

    def atender():
        for _ in range(3):
            conexao, _ = escuta.accept()
            try:
                with contexto.wrap_socket(conexao, server_side=True) as segura:
                    segura.recv(1)
            except OSError:
                conexao.close()

    threading.Thread(target=atender, daemon=True).start()
    alvo = replace(ALVO, tipo=Tipo.TLS, endereco="localhost", porta=escuta.getsockname()[1])
    confiavel = replace(alvo, arquivo_ca=str(cert))

    resultado = verificar(replace(confiavel, dias_aviso=21))
    assert resultado.estado is Estado.ATENCAO
    assert "vence em 9 dia" in resultado.detalhe
    assert verificar(replace(confiavel, dias_aviso=3)).estado is Estado.OK
    assert "certificado recusado" in verificar(alvo).detalhe
    escuta.close()
