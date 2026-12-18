"""Command-line input / context budget check; uses the same validation as the API."""
import argparse
import json
from pathlib import Path

from main import PromptInput
from token_utils import count_tokens_with_overflow


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--version", choices=("before", "after"), default="after")
    parser.add_argument("--model", default="gpt-4o")
    parser.add_argument("--reserve", type=int, default=512)
    parser.add_argument("--framing", type=int, default=12)
    parser.add_argument("--max-input-tokens", type=int, required=True)
    parser.add_argument("--allow-proxy", action="store_true")
    args = parser.parse_args()
    if args.max_input_tokens < 0:
        parser.error("--max-input-tokens must be nonnegative")
    try:
        payload = json.loads(args.fixture.read_text(encoding="utf-8"))[args.version]
        data = PromptInput(**payload, model=args.model, reserve_output=args.reserve, framing_tokens=args.framing)
        result = count_tokens_with_overflow(**data.model_dump())
    except (ValueError, TypeError, KeyError, OSError) as error:
        parser.exit(2, f"Invalid budget configuration: {error}\n")

    print(json.dumps({key: result[key] for key in (
        "model", "count_method", "token_count", "headroom", "counts"
    )}, indent=2))
    if result["count_method"] == "proxy" and not args.allow_proxy:
        parser.exit(2, "Proxy count: pass --allow-proxy to enforce an estimated budget.\n")
    if result["token_count"] > args.max_input_tokens or result["headroom"] < 0:
        parser.exit(1, "Prompt budget exceeded.\n")


if __name__ == "__main__":
    main()
