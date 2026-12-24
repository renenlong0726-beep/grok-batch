# grok-batch

Batch processing with the Grok API (xAI): run one prompt over every line of a file — translate, summarize, or anything custom. Zero dependencies, standard library only.

Pairs with [grok-mini](https://github.com/renenlong0726-beep/grok-mini), the tiny Grok API client.

## Install

```bash
pip install .
```

## Setup

Create an API key at https://console.x.ai and set it:

```bash
export XAI_API_KEY="xai-..."
```

Note: the Grok API is billed from prepaid credits (minimum top-up $5). There is no free tier. A Grok subscription does not fund API usage.

## Usage

```bash
# Translate every line to Chinese
python -m grokbatch --task translate --to zh input.txt -o out.jsonl

# One-sentence summary per line
python -m grokbatch --task summarize input.txt -o out.jsonl

# Your own prompt ({text} is replaced by each line)
python -m grokbatch --task custom --prompt "Extract the names from: {text}" input.txt

# Resume an interrupted run (skips lines already in the output)
python -m grokbatch --task translate --to ja input.txt -o out.jsonl --resume

# Only the first 10 lines, 2 seconds between calls
python -m grokbatch --task summarize input.txt --limit 10 --delay 2
```

Input is a text file (one item per line) or JSONL (one object per line, using its `"text"` field). Output is JSONL, one object per item:

```json
{"input": "Hello world", "output": "你好，世界"}
{"input": "bad line", "error": "Grok API error 401: ..."}
```

A failed item is recorded and the batch continues — one bad line never kills the run.

## Options

| Option | Default | Meaning |
|---|---|---|
| `--task` | `translate` | `translate`, `summarize`, or `custom` |
| `--to` | `zh` | target language for translate (`zh`, `en`, `ja`, ...) |
| `--prompt` | — | prompt template for `custom`, must contain `{text}` |
| `--model` | `grok-4.7` | Grok model to use |
| `--delay` | `1.0` | seconds between calls (mind the rate limit) |
| `--limit` | — | process at most N items |
| `--resume` | off | skip items already in the output file |
| `-o, --output` | `<input>.out.jsonl` | output JSONL file |

## Python API

```python
from grokbatch import GrokBatch

batch = GrokBatch()  # reads XAI_API_KEY
ok, failed = batch.run(["hello", "world"], task="translate", output_path="out.jsonl", target="zh")
```

## Tests

```bash
python -m unittest discover -s tests -v
```

No network access needed — HTTP is mocked.

## License

MIT. See [LICENSE](LICENSE).
