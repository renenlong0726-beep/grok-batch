"""Batch processing with the Grok API (xAI): translate, summarize, or run a
custom prompt over every line of a file.

Zero dependencies — standard library only.

Example::

    export XAI_API_KEY="xai-..."
    python -m grokbatch --task translate --to zh input.txt -o out.jsonl
    python -m grokbatch --task summarize input.txt -o out.jsonl
    python -m grokbatch --task custom --prompt "Extract the names from: {text}" input.txt

Input is a text file (one item per line) or JSONL (one object per line,
using its "text" field). Output is JSONL: one {"input": ..., "output": ...}
object per item (or {"input": ..., "error": ...} when an item fails).
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request

__version__ = "0.1.0"

DEFAULT_BASE_URL = "https://api.x.ai/v1"
DEFAULT_MODEL = "grok-4.7"
DEFAULT_TIMEOUT = 60

TASKS = ("translate", "summarize", "custom")


class BatchError(Exception):
    """Raised for configuration problems (missing key, bad input, ...)."""


def read_items(path):
    """Read items from a .txt file (one per line) or .jsonl file."""
    items = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            if path.endswith(".jsonl"):
                try:
                    obj = json.loads(line)
                except ValueError:
                    items.append(line)
                else:
                    items.append(obj.get("text", line) if isinstance(obj, dict) else str(obj))
            else:
                items.append(line)
    return items


def build_messages(task, text, prompt=None, target="zh"):
    """Build the chat messages for one item."""
    if task == "translate":
        lang = {"zh": "Chinese", "en": "English", "ja": "Japanese"}.get(target, target)
        return [
            {"role": "system", "content": f"You are a translator. Translate the following text to {lang}. Reply with only the translation."},
            {"role": "user", "content": text},
        ]
    if task == "summarize":
        return [
            {"role": "system", "content": "Summarize the following text in one sentence."},
            {"role": "user", "content": text},
        ]
    if task == "custom":
        if not prompt or "{text}" not in prompt:
            raise BatchError('custom task needs --prompt containing "{text}"')
        return [{"role": "user", "content": prompt.format(text=text)}]
    raise BatchError(f"unknown task: {task!r} (choose from {', '.join(TASKS)})")


class GrokBatch:
    """Run one Grok prompt over every item of a file, writing JSONL results."""

    def __init__(self, api_key=None, base_url=DEFAULT_BASE_URL,
                 model=DEFAULT_MODEL, timeout=DEFAULT_TIMEOUT, delay=1.0):
        self.api_key = api_key or os.environ.get("XAI_API_KEY")
        if not self.api_key:
            raise BatchError(
                "no API key: pass api_key=... or set XAI_API_KEY "
                "(create one at https://console.x.ai)"
            )
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.delay = delay

    def run(self, items, task, output_path, prompt=None, target="zh",
            limit=None, resume=False, progress=None):
        """Process items, append results to output_path, return (ok, failed)."""
        done = set()
        if resume and os.path.exists(output_path):
            with open(output_path, "r", encoding="utf-8") as fh:
                for line in fh:
                    try:
                        done.add(json.loads(line).get("input"))
                    except ValueError:
                        pass
        total = len(items) if limit is None else min(limit, len(items))
        ok = failed = 0
        with open(output_path, "a", encoding="utf-8") as out:
            for index, item in enumerate(items[:total]):
                if item in done:
                    continue
                try:
                    messages = build_messages(task, item, prompt, target)
                    reply = self._chat(messages)
                    record = {"input": item, "output": reply}
                    ok += 1
                except Exception as exc:  # one bad item must not kill the batch
                    record = {"input": item, "error": str(exc)}
                    failed += 1
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
                out.flush()
                if progress:
                    progress(index + 1, total, record)
                if self.delay and index + 1 < total:
                    time.sleep(self.delay)
        return ok, failed

    def _chat(self, messages, retries=1):
        body = json.dumps({"model": self.model, "messages": messages}).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + "/chat/completions", data=body, method="POST",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "User-Agent": f"grok-batch/{__version__}",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
            return data["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            try:
                detail = json.loads(detail).get("error", {}).get("message", detail)
            except (ValueError, AttributeError):
                pass
            if exc.code == 429 and retries > 0:
                time.sleep(2)
                return self._chat(messages, retries - 1)
            raise BatchError(f"Grok API error {exc.code}: {detail}")
        except urllib.error.URLError as exc:
            raise BatchError(f"could not reach the Grok API: {exc.reason}")


def _progress(done, total, record):
    status = "ok" if "output" in record else f"error: {record.get('error')}"
    print(f"[{done}/{total}] {status}", file=sys.stderr)
