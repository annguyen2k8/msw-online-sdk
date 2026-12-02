"""Unit tests for Engine.IO/Socket.IO codecs, schemas, registry, and session redaction."""

from pathlib import Path

import pytest

from minesweeper_sdk import (
    AuthConfig,
    ClientConfig,
    ConfigError,
    MinesweeperClient,
    ProtocolError,
    UnknownControllerError,
    ValidationError,
)
from minesweeper_sdk.__main__ import main as cli_main
from minesweeper_sdk.auth.session import SessionState
from minesweeper_sdk.rpc.correlation import RequestIdAllocator
from minesweeper_sdk.transport.engineio import EngineIOPacketType, decode_engineio, encode_engineio
from minesweeper_sdk.transport.socketio import SocketIOPacketType, decode_socketio, encode_socketio

ROOT = Path(__file__).resolve().parents[2]


def test_engineio_codec():
    raw_open = '0{"sid":"abc","upgrades":[],"pingInterval":4000,"pingTimeout":10000,"maxPayload":1000000}'
    pkt = decode_engineio(raw_open)
    assert pkt.packet_type == EngineIOPacketType.OPEN
    assert pkt.handshake is not None
    assert pkt.handshake.ping_interval_ms == 4000
    assert "<REDACTED>" in repr(pkt.handshake)

    assert encode_engineio(EngineIOPacketType.PONG) == "3"
    assert decode_engineio("2").packet_type == EngineIOPacketType.PING

    with pytest.raises(ProtocolError):
        decode_engineio("")
    with pytest.raises(ProtocolError):
        decode_engineio("9invalid")


def test_socketio_codec():
    pkt = decode_socketio('2["response",[1001,"ApiEvent",[{"ok":true}]]]')
    assert pkt.packet_type == SocketIOPacketType.EVENT
    assert pkt.data[0] == "response"

    ack = decode_socketio("30[]")
    assert ack.packet_type == SocketIOPacketType.ACK
    assert ack.ack_id == 0
    assert ack.data == []

    ns_pkt = decode_socketio('2/custom,["ping"]')
    assert ns_pkt.namespace == "/custom"

    encoded = encode_socketio(SocketIOPacketType.EVENT, ["p"], ack_id=0)
    assert encoded == '20["p"]'

    with pytest.raises(ProtocolError):
        decode_socketio("51-")


def test_auth_config_and_session_redaction():
    with pytest.raises(ConfigError):
        AuthConfig(device_id="too_long")

    state = SessionState(device_id="abc1234", user_id=42, session_id=99, _session_token="SECRET_TOK", _ticket="SECRET_TKT")
    r = repr(state)
    assert "SECRET_TOK" not in r
    assert "SECRET_TKT" not in r
    assert "main3" in r
    state.clear()
    assert not state.is_active


def test_registry_and_schema_validation():
    client = MinesweeperClient(ClientConfig(protocol_root=ROOT))
    assert len(client.controllers) == 250
    assert client.capabilities.total_controllers == 250
    assert client.capabilities.runtime_verified_controllers == 40

    ranks = client.get_controller("GetRanksTableWS")
    assert ranks.nullable_request is True
    assert client.validator.validate_request(ranks, None) is None
    with pytest.raises(ValidationError):
        client.validator.validate_request(ranks, {})

    search_meta = client.get_controller("SearchUserWS")
    assert client.validator.validate_request(search_meta, {"query": "abc", "isFinal": True}) == {"query": "abc", "isFinal": True}
    with pytest.raises(ValidationError):
        client.validator.validate_request(search_meta, {"query": "abc", "isFinal": "yes"})
    with pytest.raises(ValidationError):
        client.validator.validate_request(search_meta, None)

    with pytest.raises(UnknownControllerError):
        client.get_controller("DoesNotExistWS")


def test_request_id_allocator_wraps():
    alloc = RequestIdAllocator(start=1000, maximum=1002)
    assert [alloc.next_id() for _ in range(4)] == [1000, 1001, 1002, 1000]


def test_offline_cli(capsys):
    rc = cli_main(["inspect", "--root", str(ROOT)])
    assert rc == 0
    out = capsys.readouterr().out
    assert '"total_controllers": 250' in out

    rc2 = cli_main(["inspect", "--root", str(ROOT), "--controller", "GetRanksTableWS"])
    assert rc2 == 0
    assert '"GetRanksTableWS"' in capsys.readouterr().out

    rc3 = cli_main(["inspect", "--root", str(ROOT), "--frames"])
    assert rc3 == 0
    assert '"total_frames": 51' in capsys.readouterr().out
