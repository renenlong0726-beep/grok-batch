"""Command line: python -m grokbatch --task translate --to zh input.txt -o out.jsonl

Usage:
    python -m grokbatch --task translate [--to zh] INPUT [-o OUTPUT]
    python -m grokbatch --task summarize INPUT [-o OUTPUT]
    python -m grokbatch --task custom --prompt "Do ... with: {text}" INPUT [-o OUTPUT]

Options:
    --model MODEL     Grok model (default: grok-4.7)
    --delay SECONDS   pause between calls (default: 1.0)
    --limit N         process at most N items
    --resume          skip items already in the output file
    -o, --output FILE output JSONL file (default: <input>.out.jsonl)
"""

import argparse
import sys

from .batch import _progress, BatchError, GrokBatch, TASKS, read_items


def main(argv=None):
    parser = argparse.ArgumentParser(prog="grokbatch", description="Batch processing with the Grok API.")
    parser.add_argument("input", help="input .txt (one item per line) or .jsonl file")
    parser.add_argument("--task", choices=TASKS, default="translate")
    parser.add_argument("--to", default="zh", help="target language for translate (default: zh)")
    parser.add_argument("--prompt", default=None, help='prompt template for custom task, must contain "{text}"')
    parser.add_argument("--model", default=None)
    parser.add_argument("--delay", type=float, default=1.0)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("-o", "--output", default=None)
    args = parser.parse_args(argv)

    try:
        items = read_items(args.input)
    except OSError as exc:
        print(f"grok-batch: cannot read {args.input}: {exc}", file=sys.stderr)
        return 2
    if not items:
        print(f"grok-batch: no items found in {args.input}", file=sys.stderr)
        return 2

    output = args.output or (args.input + ".out.jsonl")
    try:
        batch = GrokBatch(model=args.model or "grok-4.7", delay=args.delay)
        ok, failed = batch.run(
            items, args.task, output, prompt=args.prompt, target=args.to,
            limit=args.limit, resume=args.resume, progress=_progress,
        )
    except BatchError as exc:
        print(f"grok-batch: {exc}", file=sys.stderr)
        return 1
    print(f"done: {ok} ok, {failed} failed -> {output}", file=sys.stderr)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
