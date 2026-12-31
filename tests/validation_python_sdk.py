"""Exercise the SDK's request lifecycle without a running cache service."""

import json
import socketserver
import threading
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from flatcake_sdk import FlatCake, FlatCakeError


class SingleReplySocket:
    def __init__(self, reply):
        self.reply = reply
        self.requests = []
        self.closed = False

    def sendall(self, request):
        if self.closed or self.requests:
            raise BrokenPipeError("one request per connection")
        self.requests.append(request)

    def recv(self, size):
        reply, self.reply = self.reply, b""
        return reply

    def close(self):
        self.closed = True


class SDKConnectionTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        Path(self.directory.name, "flatcake-service.json").write_text(
            json.dumps({"port": 54321, "token": "synthetic"}), encoding="utf-8"
        )

    def test_context_manager_uses_fresh_connection_for_second_request(self):
        status = SingleReplySocket(b'{"status":"running","runtimes":0}\n')
        cache = SingleReplySocket(b'{"ram":{"hits":3}}\n')
        with patch("flatcake_sdk.socket.create_connection", side_effect=[status, cache]) as connect:
            with FlatCake(data_dir=self.directory.name) as client:
                self.assertEqual(client.status().status, "running")
                self.assertEqual(client.kv_cache().dram_hits, 3)
        self.assertEqual(connect.call_count, 2)
        self.assertTrue(status.closed)
        self.assertTrue(cache.closed)

    def test_two_requests_against_one_reply_tcp_service(self):
        received = []

        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                body = json.loads(self.rfile.readline())
                received.append(body["method"])
                self.wfile.write(b'{"status":"running"}\n')

        with socketserver.TCPServer(("127.0.0.1", 0), Handler) as server:
            Path(self.directory.name, "flatcake-service.json").write_text(
                json.dumps({"port": server.server_address[1], "token": "synthetic"}),
                encoding="utf-8",
            )
            worker = threading.Thread(target=server.serve_forever)
            worker.start()
            try:
                with FlatCake(data_dir=self.directory.name, timeout_s=1) as client:
                    self.assertEqual(client.status().status, "running")
                    self.assertEqual(client.status().status, "running")
            finally:
                server.shutdown()
                worker.join()
        self.assertEqual(received, ["status", "status"])

    def test_requests_use_compact_json_lines(self):
        connection = SingleReplySocket(b'{"status":"running"}\n')
        with patch("flatcake_sdk.socket.create_connection", return_value=connection):
            client = FlatCake(data_dir=self.directory.name)
            self.addCleanup(client.close)
            client.status()
        self.assertEqual(
            connection.requests, [b'{"method":"status","token":"synthetic"}\n']
        )

    def test_error_closes_socket_and_allows_next_request(self):
        failure = SingleReplySocket(b'{"error":"unavailable"}\n')
        status = SingleReplySocket(b'{"status":"running"}\n')
        with patch("flatcake_sdk.socket.create_connection", side_effect=[failure, status]):
            client = FlatCake(data_dir=self.directory.name)
            self.addCleanup(client.close)
            with self.assertRaisesRegex(FlatCakeError, "unavailable"):
                client.status()
            self.assertTrue(failure.closed)
            self.assertEqual(client.status().status, "running")
        self.assertTrue(status.closed)


if __name__ == "__main__":
    unittest.main()
