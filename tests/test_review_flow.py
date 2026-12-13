import io
import os
import socket
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import reviewer
from protocol import receive_message, send_message
from tts_server import handle_request


class ReviewFlowTests(unittest.TestCase):
    def setUp(self):
        self.code = "print('synthetic clipboard')"
        self.stdout = io.StringIO()
        self.stderr = io.StringIO()
        self.fetch = Mock(return_value="A synthetic review.")
        self.speak = Mock()
        for context in (
            patch.dict(sys.modules, {"pyperclip": SimpleNamespace(paste=lambda: self.code)}),
            patch.object(reviewer, "get_code_review", self.fetch),
            patch.object(reviewer, "speak_as_stewie", self.speak),
            redirect_stdout(self.stdout),
            redirect_stderr(self.stderr),
        ):
            self.enterContext(context)

    def test_denial_skips_provider_and_audio(self):
        with patch.object(reviewer, "approved_code", return_value=False):
            self.assertEqual(reviewer.main(), 0)
        self.fetch.assert_not_called()
        self.speak.assert_not_called()
        self.assertNotIn(self.code, self.stdout.getvalue())

    def test_invalid_clipboard_skips_provider_and_audio(self):
        self.code = " "
        self.assertEqual(reviewer.main(), 1)
        self.fetch.assert_not_called()
        self.speak.assert_not_called()

    def test_approval_submits_code_and_speaks_review(self):
        with patch.object(reviewer, "approved_code", return_value=True) as approve:
            self.assertEqual(reviewer.main(), 0)
        approve.assert_called_once_with(self.code)
        self.fetch.assert_called_once_with(self.code)
        self.speak.assert_called_once_with("A synthetic review.")

    def test_text_only_does_not_contact_audio_server(self):
        with patch.object(reviewer, "approved_code", return_value=True):
            self.assertEqual(reviewer.main(text_only=True), 0)
        self.fetch.assert_called_once_with(self.code)
        self.speak.assert_not_called()
        self.assertIn("A synthetic review.", self.stdout.getvalue())

    def test_provider_failure_hides_exception_payload_and_skips_audio(self):
        self.fetch.side_effect = RuntimeError("synthetic private provider payload")
        with patch.object(reviewer, "approved_code", return_value=True):
            self.assertEqual(reviewer.main(), 1)
        self.speak.assert_not_called()
        self.assertIn("RuntimeError", self.stderr.getvalue())
        self.assertNotIn("synthetic private provider payload", self.stderr.getvalue())

    def test_audio_failure_returns_error_without_logging_exception_payload(self):
        self.speak.side_effect = OSError("synthetic private audio payload")
        with patch.object(reviewer, "approved_code", return_value=True):
            self.assertEqual(reviewer.main(), 1)
        self.assertIn("OSError", self.stderr.getvalue())
        self.assertNotIn("synthetic private audio payload", self.stderr.getvalue())


class ProviderConfigurationTests(unittest.TestCase):
    def test_selected_model_is_forwarded_to_provider(self):
        create = Mock(return_value=SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="Synthetic review."))],
        ))
        groq = Mock(return_value=SimpleNamespace(chat=SimpleNamespace(
            completions=SimpleNamespace(create=create),
        )))
        load_dotenv = Mock()
        with (
            patch.dict(os.environ, {"GROQ_MODEL": "synthetic-model", "GROQ_API_KEY": "synthetic-key"}),
            patch.dict(sys.modules, {
                "groq": SimpleNamespace(Groq=groq),
                "dotenv": SimpleNamespace(load_dotenv=load_dotenv),
            }),
        ):
            self.assertEqual(reviewer.get_code_review("print('synthetic')"), "Synthetic review.")
        self.assertEqual(create.call_args.kwargs["model"], "synthetic-model")
        load_dotenv.assert_called_once_with(reviewer.ROOT / ".env")


class AudioReplyTests(unittest.TestCase):
    def test_failed_reply_does_not_open_output(self):
        with (
            patch.object(reviewer.socket, "create_connection") as connect,
            patch.object(reviewer, "send_message"),
            patch.object(reviewer, "receive_message", return_value={"status": "error"}),
            patch.object(reviewer, "audio_path") as output,
        ):
            with self.assertRaisesRegex(RuntimeError, "could not generate audio"):
                reviewer.speak_as_stewie("Synthetic review.")
        connect.assert_called_once_with(("127.0.0.1", 65432), timeout=5)
        output.assert_not_called()

    def test_success_reply_requires_output_file(self):
        with (
            patch.object(reviewer.socket, "create_connection"),
            patch.object(reviewer, "send_message"),
            patch.object(reviewer, "uuid4", return_value=SimpleNamespace(hex="a" * 32)),
            patch.object(reviewer, "receive_message", return_value={"status": "ok", "request_id": "a" * 32}),
            patch.object(reviewer, "audio_path") as output,
        ):
            output.return_value.is_file.return_value = False
            with self.assertRaisesRegex(RuntimeError, "Audio output missing"):
                reviewer.speak_as_stewie("Synthetic review.")

    def test_mismatched_response_does_not_open_another_reviews_audio(self):
        with (
            patch.object(reviewer.socket, "create_connection"),
            patch.object(reviewer, "send_message"),
            patch.object(reviewer, "receive_message", return_value={"status": "ok", "request_id": "wrong"}),
            patch.object(reviewer, "audio_path") as output,
        ):
            with self.assertRaises(RuntimeError):
                reviewer.speak_as_stewie("Synthetic review.")
        output.assert_not_called()


class ServerTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.audio_dir = Path(directory)
        self.enterContext(patch("protocol.AUDIO_DIR", self.audio_dir))

    def request(self, request_id, save):
        client, server = socket.socketpair()
        with client, server:
            send_message(client, {"text": "Synthetic review", "request_id": request_id})
            handle_request(server, save)
            return receive_message(client)

    def test_requests_publish_distinct_complete_files(self):
        def save(text, path):
            self.assertEqual(text, "Synthetic review")
            path.write_bytes(b"synthetic audio")

        for request_id in ("a" * 32, "b" * 32):
            self.assertEqual(self.request(request_id, save), {"status": "ok", "request_id": request_id})
        self.assertEqual({file.stem for file in self.audio_dir.iterdir()}, {"a" * 32, "b" * 32})

    def test_failed_write_leaves_no_partial_file(self):
        def save(text, path):
            path.write_bytes(b"incomplete")
            raise OSError("synthetic private detail")

        self.assertEqual(self.request("a" * 32, save), {"status": "error"})
        self.assertFalse(list(self.audio_dir.iterdir()))
