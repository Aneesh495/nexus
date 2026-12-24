#
# Copyright (c) 2026, Nexus Distributed Data Grid Authors
# Licensed under the Apache License, Version 2.0
#

import io
import pytest
import sys
import os
from unittest.mock import MagicMock, patch

# Add python directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from nexus_client import NexusClient, NexusClientError
from benchmark_ycsb import YcsbWorkload


def test_client_read_response_types():
    """Verify RESP2 and RESP3 deserialization for various data types."""
    client = NexusClient()

    # Simple String
    client._rfile = io.BytesIO(b"+OK\r\n")
    assert client._read_response() == "OK"

    # Error
    client._rfile = io.BytesIO(b"-ERR syntax error\r\n")
    with pytest.raises(NexusClientError) as exc_info:
        client._read_response()
    assert "syntax error" in str(exc_info.value)

    # Integer
    client._rfile = io.BytesIO(b":42\r\n")
    assert client._read_response() == 42

    # Bulk String
    client._rfile = io.BytesIO(b"$5\r\nhello\r\n")
    assert client._read_response() == "hello"

    # Null Bulk String
    client._rfile = io.BytesIO(b"$-1\r\n")
    assert client._read_response() is None

    # Array
    client._rfile = io.BytesIO(b"*2\r\n$3\r\nfoo\r\n$3\r\nbar\r\n")
    assert client._read_response() == ["foo", "bar"]

    # RESP3 Boolean
    client._rfile = io.BytesIO(b"#t\r\n")
    assert client._read_response() is True

    # RESP3 Double
    client._rfile = io.BytesIO(b",3.14\r\n")
    assert client._read_response() == 3.14

    # RESP3 Null
    client._rfile = io.BytesIO(b"_\r\n")
    assert client._read_response() is None


@pytest.mark.parametrize("step", ["connect", "makefile"])
def test_connect_failure_closes_socket_and_can_retry(step):
    first, second = MagicMock(), MagicMock()
    getattr(first, step).side_effect = OSError("simulated setup failure")
    second.makefile.return_value = io.BytesIO(b"+PONG\r\n")
    client = NexusClient()
    with patch("nexus_client.socket.socket", side_effect=[first, second]):
        with pytest.raises(OSError, match="simulated setup failure"):
            client.connect()
        first.close.assert_called_once()
        assert not client.is_connected()
        assert client.ping() == "PONG"
        client.close()
        second.close.assert_called_once()


def test_ycsb_workload_initialization():
    """Verify YCSB workload configuration parameters."""
    wl = YcsbWorkload(host="127.0.0.1", port=6379, workload_type="B", value_size_bytes=64)
    assert wl.workload_type == "B"
    assert len(wl.payload) == 64
    assert wl.keyspace_size == 10000


@pytest.mark.parametrize("failure", ["eof", "timeout", "send"])
def test_transport_failure_disconnects_without_replaying(failure):
    first, second = MagicMock(), MagicMock()
    first.makefile.return_value = io.BytesIO()
    second.makefile.return_value = io.BytesIO(b"+PONG\r\n")
    error = NexusClientError
    if failure == "timeout":
        first.makefile.return_value = MagicMock()
        first.makefile.return_value.readline.side_effect = TimeoutError("read timed out")
        error = TimeoutError
    elif failure == "send":
        first.sendall.side_effect = BrokenPipeError("peer went away")
        error = BrokenPipeError

    with patch("nexus_client.socket.create_connection", side_effect=[first, second]) as connect:
        with NexusClient() as client:
            with pytest.raises(error):
                client.incr("counter")
            assert connect.call_count == 1
            first.sendall.assert_called_once()
            first.close.assert_called_once()
            assert not client.is_connected()
            assert client.ping() == "PONG"
            assert connect.call_count == 2
            second.sendall.assert_called_once()


def test_server_error_keeps_connection_for_the_next_command():
    peer = MagicMock()
    peer.makefile.return_value = io.BytesIO(b"-ERR invalid value\r\n+PONG\r\n")
    with patch("nexus_client.socket.create_connection", return_value=peer) as connect:
        with NexusClient() as client:
            with pytest.raises(NexusClientError, match="invalid value"):
                client.incr("counter")
            assert client.is_connected()
            assert client.ping() == "PONG"
            connect.assert_called_once()


@pytest.mark.parametrize("truncated", [b"+PO", b"$4\r\nPO", b"$4\r\nPONG\r"])
def test_eof_mid_response_disconnects_without_replaying(truncated):
    first, second = MagicMock(), MagicMock()
    first.makefile.return_value = io.BytesIO(truncated)
    second.makefile.return_value = io.BytesIO(b"+PONG\r\n")
    with patch("nexus_client.socket.create_connection", side_effect=[first, second]) as connect:
        with NexusClient() as client:
            with pytest.raises(NexusClientError, match="closed connection prematurely"):
                client.ping()
            first.sendall.assert_called_once()
            first.close.assert_called_once()
            assert connect.call_count == 1
            assert not client.is_connected()
            assert client.ping() == "PONG"
            assert connect.call_count == 2


@pytest.mark.parametrize(("operations", "threads", "batches"), [(10, 3, [3, 3, 4]), (3, 8, [1, 1, 1])])
def test_benchmark_runs_each_requested_operation(operations, threads, batches):
    from benchmark_ycsb import run_benchmark

    with patch("benchmark_ycsb.YcsbWorkload") as workload:
        instance = workload.return_value
        instance.run_worker.side_effect = lambda count: [1.0] * count
        result = run_benchmark(threads=threads, total_ops=operations)

    assert result["total_ops"] == operations
    assert sorted(call.args[0] for call in instance.run_worker.call_args_list) == batches


@pytest.mark.parametrize(("threads", "operations"), [(0, 5), (-1, 5), (2, 0), (2, -1)])
def test_benchmark_rejects_invalid_work_before_opening_connections(threads, operations):
    from benchmark_ycsb import run_benchmark

    with patch("benchmark_ycsb.YcsbWorkload") as workload:
        with pytest.raises(ValueError, match="must be positive"):
            run_benchmark(threads=threads, total_ops=operations)
        workload.assert_not_called()


def test_nested_error_disconnects_before_next_command_can_consume_array_tail():
    first, second = MagicMock(), MagicMock()
    first.makefile.return_value = io.BytesIO(b"*2\r\n-ERR nested error\r\n+ARRAY-TAIL\r\n")
    second.makefile.return_value = io.BytesIO(b"+PONG\r\n")
    with patch("nexus_client.socket.create_connection", side_effect=[first, second]) as connect:
        with NexusClient() as client:
            with pytest.raises(NexusClientError, match="nested error"):
                client.mget("a", "b")
            assert not client.is_connected()
            first.close.assert_called_once()
            first.sendall.assert_called_once()
            assert client.ping() == "PONG"
            assert connect.call_count == 2
            second.sendall.assert_called_once()
