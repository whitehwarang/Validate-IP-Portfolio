"""기동 관련: 포트 사용 중 대체(시나리오 33), 127.0.0.1 바인딩."""
from __future__ import annotations

import socket

from relay.__main__ import bind
from relay.config import Config
from relay.server import RelayState


def test_port_in_use_falls_back_to_free_port(capsys):
    busy = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    busy.bind(("127.0.0.1", 0))
    busy.listen(1)
    port = busy.getsockname()[1]
    try:
        server = bind(RelayState(Config(port=port)), port)
        try:
            host, got = server.server_address[:2]
            assert host == "127.0.0.1"
            assert got != port and got > 0
            assert "사용 중" in capsys.readouterr().out
        finally:
            server.server_close()
    finally:
        busy.close()


def test_preferred_port_used_when_free():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    server = bind(RelayState(Config(port=port)), port)
    try:
        assert server.server_address[1] == port
    finally:
        server.server_close()
