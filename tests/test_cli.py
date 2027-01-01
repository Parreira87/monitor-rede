import json

from monitor_rede.cli import main


def arquivo(tmp_path, porta, nome="Serviço"):
    caminho = tmp_path / "alvos.json"
    alvo = {"nome": nome, "tipo": "tcp", "endereco": "127.0.0.1", "porta": porta, "tentativas": 1}
    caminho.write_text(json.dumps({"alvos": [alvo]}), encoding="utf-8")
    return str(caminho)


def test_fluxo_completo(tmp_path, servidor, capsys):
    banco, html = str(tmp_path / "h.db"), tmp_path / "s.html"
    alvos = arquivo(tmp_path, servidor.server_port, "<script>x</script>")
    assert main(["verificar", alvos, "--banco", banco, "--html", str(html), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["estado"] == "OK"
    assert "<script>x" not in html.read_text(encoding="utf-8")
    assert main(["disponibilidade", "--banco", banco]) == 0
    assert "100.00%" in capsys.readouterr().out


def test_codigo_de_saida_em_falha_e_erro(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["verificar", arquivo(tmp_path, 1)]) == 1
    assert main(["verificar", "nao-existe.json"]) == 2
    assert main(["disponibilidade", "--banco", "nao-existe.db"]) == 2
    assert "Traceback" not in capsys.readouterr().err
