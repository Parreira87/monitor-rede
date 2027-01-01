import json

import pytest

from monitor_rede.configuracao import ErroConfiguracao, carregar
from monitor_rede.modelos import Tipo


def gravar(tmp_path, *alvos):
    caminho = tmp_path / "alvos.json"
    caminho.write_text(json.dumps({"alvos": alvos}), encoding="utf-8")
    return caminho


def test_carrega_com_valores_padrao(tmp_path):
    alvo = carregar(gravar(tmp_path, {"nome": "Site", "tipo": "tls", "endereco": "ex.com"}))[0]
    assert (alvo.tipo, alvo.porta, alvo.tentativas) == (Tipo.TLS, 443, 2)


@pytest.mark.parametrize(
    ("item", "trecho"),
    [
        ({"tipo": "ping", "endereco": "a"}, "nome"),
        ({"nome": "A", "tipo": "ftp", "endereco": "a"}, "tipo"),
        ({"nome": "A", "tipo": "ping", "endereco": "-f"}, "endereço inválido"),
        ({"nome": "A", "tipo": "ping", "endereco": "a; reboot"}, "endereço inválido"),
        ({"nome": "A", "tipo": "http", "endereco": "file:///etc/passwd"}, "http://"),
        ({"nome": "A", "tipo": "http", "endereco": "http://[erro"}, "http://"),
        ({"nome": "A", "tipo": "tcp", "endereco": "a"}, "porta"),
        ({"nome": "A", "tipo": "tcp", "endereco": "a", "porta": 70000}, "porta"),
        ({"nome": "A", "tipo": "tcp", "endereco": "a", "porta": True}, "porta"),
        ({"nome": "A", "tipo": "ping", "endereco": "a", "tentativas": 1.5}, "tentativas"),
        ({"nome": "A", "tipo": "ping", "endereco": "a", "limte": 1}, "desconhecido"),
        ("texto", "objeto"),
    ],
)
def test_recusa_alvo_invalido(tmp_path, item, trecho):
    with pytest.raises(ErroConfiguracao, match=trecho):
        carregar(gravar(tmp_path, item))


def test_recusa_nomes_repetidos(tmp_path):
    item = {"nome": "A", "tipo": "ping", "endereco": "a"}
    with pytest.raises(ErroConfiguracao, match="repetidos"):
        carregar(gravar(tmp_path, item, item))


@pytest.mark.parametrize("texto", ["{", "[]", '{"alvos": []}'])
def test_recusa_arquivo_invalido(tmp_path, texto):
    caminho = tmp_path / "alvos.json"
    caminho.write_text(texto, encoding="utf-8")
    with pytest.raises(ErroConfiguracao):
        carregar(caminho)
