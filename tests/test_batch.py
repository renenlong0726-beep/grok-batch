"""Unit tests for grok-batch. No network access — HTTP is mocked."""

import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from grokbatch import BatchError, GrokBatch, build_messages, read_items


def _fake_response(text):
    response = MagicMock()
    response.read.return_value = json.dumps(
        {"choices": [{"message": {"role": "assistant", "content": text}}]}
    ).encode("utf-8")
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    return response


class TestReadItems(unittest.TestCase):
    def test_txt_one_per_line(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as fh:
            fh.write("hello\n\nworld\n")
            path = fh.name
        try:
            self.assertEqual(read_items(path), ["hello", "world"])
        finally:
            os.unlink(path)

    def test_jsonl_text_field(self):
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as fh:
            fh.write('{"text": "one"}\n{"text": "two"}\n')
            path = fh.name
        try:
            self.assertEqual(read_items(path), ["one", "two"])
        finally:
            os.unlink(path)


class TestBuildMessages(unittest.TestCase):
    def test_translate(self):
        messages = build_messages("translate", "hello", target="zh")
        self.assertIn("Chinese", messages[0]["content"])
        self.assertEqual(messages[1]["content"], "hello")

    def test_summarize(self):
        messages = build_messages("summarize", "long text")
        self.assertIn("Summarize", messages[0]["content"])

    def test_custom_needs_placeholder(self):
        with self.assertRaises(BatchError):
            build_messages("custom", "x", prompt="no placeholder here")

    def test_custom_formats_prompt(self):
        messages = build_messages("custom", "Paris", prompt="Capital of {text}?")
        self.assertEqual(messages[0]["content"], "Capital of Paris?")


class TestGrokBatch(unittest.TestCase):
    def setUp(self):
        self.batch = GrokBatch(api_key="xai-test-key", delay=0)
        self.tmp = tempfile.mkdtemp()

    def _out(self, name="out.jsonl"):
        return os.path.join(self.tmp, name)

    def test_run_writes_jsonl(self):
        with patch("urllib.request.urlopen", return_value=_fake_response("你好")):
            ok, failed = self.batch.run(["hello", "world"], "translate", self._out())
        self.assertEqual((ok, failed), (2, 0))
        with open(self._out(), encoding="utf-8") as fh:
            records = [json.loads(line) for line in fh]
        self.assertEqual(records[0], {"input": "hello", "output": "你好"})
        self.assertEqual(records[1]["input"], "world")

    def test_failed_item_recorded_and_batch_continues(self):
        import urllib.error
        error = urllib.error.HTTPError(
            "https://api.x.ai/v1/chat/completions", 401, "Unauthorized", {}, None,
        )
        error.read = lambda: b'{"error": {"message": "bad key"}}'
        calls = {"n": 0}

        def fake_open(request, timeout=None):
            calls["n"] += 1
            if calls["n"] == 1:
                raise error
            return _fake_response("ok")

        with patch("urllib.request.urlopen", side_effect=fake_open):
            ok, failed = self.batch.run(["a", "b"], "summarize", self._out())
        self.assertEqual((ok, failed), (1, 1))
        with open(self._out(), encoding="utf-8") as fh:
            records = [json.loads(line) for line in fh]
        self.assertIn("error", records[0])
        self.assertEqual(records[1]["output"], "ok")

    def test_resume_skips_done_items(self):
        out = self._out()
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"input": "a", "output": "done"}) + "\n")
        with patch("urllib.request.urlopen", return_value=_fake_response("b-out")) as opener:
            ok, failed = self.batch.run(["a", "b"], "summarize", out, resume=True)
        self.assertEqual((ok, failed), (1, 0))
        self.assertEqual(opener.call_count, 1)
        with open(out, encoding="utf-8") as fh:
            records = [json.loads(line) for line in fh]
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["output"], "done")

    def test_limit(self):
        with patch("urllib.request.urlopen", return_value=_fake_response("x")) as opener:
            self.batch.run(["a", "b", "c"], "summarize", self._out(), limit=2)
        self.assertEqual(opener.call_count, 2)

    def test_missing_key_raises(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(BatchError):
                GrokBatch()


if __name__ == "__main__":
    unittest.main()
