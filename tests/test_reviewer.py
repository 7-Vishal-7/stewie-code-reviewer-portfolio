import socket
import unittest
from unittest.mock import Mock, patch
from protocol import send_message, receive_message, MAX_BYTES
from reviewer import approved_code

class ConsentTests(unittest.TestCase):
    def test_default_denies(self):
        self.assertFalse(approved_code("print(1)", lambda _: ""))
    def test_explicit_consent(self):
        self.assertTrue(approved_code("print(1)", lambda _: "y"))
    def test_invalid_input(self):
        for code in (" ", "x" * 12001):
            with self.assertRaises(ValueError):
                approved_code(code)

class ProtocolTests(unittest.TestCase):
    @__import__('contextlib').contextmanager
    def connected_pair(self):
        a, b = socket.socketpair()
        with a, b:
            yield a, b

    def test_roundtrip(self):
        with self.connected_pair() as (a, b):
            send_message(a, {"text": "hello ☃"})
            self.assertEqual(receive_message(b), {"text": "hello ☃"})
    def test_partial_message(self):
        with self.connected_pair() as (a, b):
            a.sendall(b'{"text":')
            a.shutdown(socket.SHUT_WR)
            with self.assertRaises(ValueError):
                receive_message(b)
    def test_oversized_message(self):
        with self.connected_pair() as (a, b):
            with self.assertRaises(ValueError):
                send_message(a, {"text": "x" * MAX_BYTES})

    def test_read_deadline_applies_across_fragments(self):
        sock = Mock()
        sock.gettimeout.return_value = 15
        sock.recv.return_value = b"{"
        with patch("protocol.monotonic", side_effect=[0, 0, 16]):
            with self.assertRaises(TimeoutError):
                receive_message(sock)
        sock.recv.assert_called_once()
        sock.settimeout.assert_called_with(15)

    def test_incoming_size_bound(self):
        with self.connected_pair() as (a, b):
            a.sendall(b"x" * MAX_BYTES)
            with self.assertRaises(ValueError):
                receive_message(b)
