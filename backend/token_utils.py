import json
from pathlib import Path

import tiktoken

CATALOG = json.loads(Path(__file__).with_name("models.json").read_text(encoding="utf-8"))


def count_tokens_with_overflow(
    prompt: str, model: str, *, retrieval: str = "", tools: str = "",
    framing_tokens: int = 0, reserve_output: int = 0,
) -> dict:
    spec = CATALOG["models"].get(model)
    if spec is None:
        raise ValueError("Unsupported model. Choose a model from the catalog.")
    limit = spec["context_window"]
    if not 0 <= reserve_output <= spec.get("max_output", limit - 1):
        raise ValueError("Output reserve exceeds the model's supported range.")
    if framing_tokens < 0:
        raise ValueError("Chat framing cannot be negative.")

    enc = tiktoken.get_encoding(spec["encoding"])
    sections = {key: enc.encode_ordinary(value) for key, value in (
        ("prompt", prompt), ("retrieval", retrieval), ("tools", tools)
    )}
    counts = {key: len(value) for key, value in sections.items()}
    input_tokens = sum(counts.values()) + framing_tokens
    headroom = limit - input_tokens - reserve_output
    input_budget = limit - reserve_output
    # The order analyzed is framing, then prompt, retrieval and tool schemas.
    # A token boundary can bisect a multibyte character; drop only a partial
    # code point at the start of a section's overflow and report that boundary.
    overflow_sections = {}
    offset = framing_tokens
    for key, tokens in sections.items():
        start = max(0, input_budget - offset)
        if start < len(tokens):
            tail = tokens[start:]
            raw = enc.decode_bytes(tail)
            clipped = raw.decode("utf-8", errors="ignore")
            overflow_sections[key] = {
                "tokens": len(tail), "text": clipped,
                "partial_character_omitted": clipped.encode("utf-8") != raw,
            }
        offset += len(tokens)
    rate = spec.get("input_usd_per_million")
    return {
        "model": model, "catalog_version": CATALOG["version"],
        "count_method": spec["method"], "encoding": spec["encoding"],
        "counts": counts | {"framing": framing_tokens},
        "token_count": input_tokens, "context_window": limit,
        "reserved_output": reserve_output, "headroom": headroom,
        "context_usage_pct": (input_tokens + reserve_output) * 100 / limit,
        "input_cost_usd": input_tokens * rate / 1_000_000 if rate is not None else None,
        "overflow_token_count": max(0, -headroom),
        "overflow_text": "\n".join(section["text"] for section in overflow_sections.values()) or None,
        "overflow_sections": overflow_sections,
    }
