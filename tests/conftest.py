import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


class _Tratador(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == "/" else 503)
        self.end_headers()

    def do_POST(self):
        tamanho = int(self.headers["Content-Length"])
        self.server.recebidos.append(self.rfile.read(tamanho))
        self.send_response(200 if self.path == "/" else 500)
        self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture
def servidor(monkeypatch):
    for nome in ("http_proxy", "HTTP_PROXY", "https_proxy", "HTTPS_PROXY", "all_proxy"):
        monkeypatch.delenv(nome, raising=False)
    http = ThreadingHTTPServer(("127.0.0.1", 0), _Tratador)
    http.recebidos = []
    tarefa = threading.Thread(target=http.serve_forever, daemon=True)
    tarefa.start()
    yield http
    http.shutdown()
    http.server_close()
