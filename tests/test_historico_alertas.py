import json
from datetime import datetime, timedelta, timezone

import pytest

from monitor_rede.alertas import ErroAlerta, enviar
from monitor_rede.historico import Historico
from monitor_rede.modelos import Alvo, Estado, Mudanca, Resultado, Tipo

ALVO = Alvo("Loja", Tipo.TCP, "10.0.0.1", 80)
AGORA = datetime.now(timezone.utc)


def resultado(estado, momento=AGORA, latencia=10.0):
    return Resultado(ALVO, estado, "detalhe", momento, latencia)


def test_so_avisa_quando_o_estado_muda():
    with Historico(":memory:") as h:
        assert h.registrar([resultado(Estado.OK)]) == []
        assert len(h.registrar([resultado(Estado.FALHA)])) == 1
        assert h.registrar([resultado(Estado.FALHA)]) == []
        volta = h.registrar([resultado(Estado.OK)])
        assert volta[0].anterior is Estado.FALHA


def test_primeira_verificacao_com_falha_avisa():
    with Historico(":memory:") as h:
        assert h.registrar([resultado(Estado.FALHA)])[0].anterior is None


def test_disponibilidade_e_limpeza():
    antigo = AGORA - timedelta(days=100)
    with Historico(":memory:") as h:
        h.registrar([resultado(Estado.FALHA, antigo, None)])
        for estado in (Estado.OK, Estado.ATENCAO, Estado.OK, Estado.FALHA):
            h.registrar([resultado(estado, latencia=None if estado is Estado.FALHA else 10.0)])
        item = h.disponibilidade(AGORA - timedelta(days=1))[0]
        assert (item.verificacoes, item.percentual, item.latencia_media) == (4, 75.0, 10.0)
        assert h.limpar(90) == 1


def test_envia_alerta_em_json(servidor):
    enviar(f"http://127.0.0.1:{servidor.server_port}/", [Mudanca(None, resultado(Estado.FALHA))])
    corpo = json.loads(servidor.recebidos[0])
    assert corpo["text"] == "[FALHA] Loja (10.0.0.1:80): detalhe"


def test_erro_do_webhook_nao_expoe_a_url(servidor):
    url = f"http://127.0.0.1:{servidor.server_port}/segredo"
    with pytest.raises(ErroAlerta) as erro:
        enviar(url, [Mudanca(None, resultado(Estado.FALHA))])
    assert "segredo" not in str(erro.value)
