# Prompt Analyzer

Compare two prompt budgets without calling a model provider. See whether the
prompt, retrieved context, tool schema, or chat framing grew, and how much room
remains after reserving output. The model catalog is shared by the API and UI.

## Run locally

Use Python 3.12+ and Node 22.12+.

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn main:app --app-dir backend --port 8000
```

In a second terminal:

```sh
cd frontend
npm ci
npm run dev
```

Vite proxies `/api` locally. For a separate deployed API set
`VITE_PUBLIC_BACKEND_URL` at build time. The first tokenizer run downloads public
tokenizer data; no model API key is needed. Analyze synthetic prompts on hosted
copies: prompt contents are sent from the browser to the analyzer API.

## One-minute demo

[Watch the 60-second demo](docs/Prompt_Analyzer_60_Second_Demo.mp4). In the sample, retrieval adds 23 tokens while the prompt and tool schema stay the same.

1. **0:00–0:20** Click **Load sample**, then **Compare budgets**. Both versions
   have the same multilingual prompt and tool schema. Only retrieval grows.
2. **0:20–0:40** Scroll to **Version 2 minus Version 1**. Point out the retrieval
   increase, reduced headroom and estimated input cost.
3. **0:40–1:00** Switch to a Claude profile and run the comparison again. The UI
   labels the count as a proxy and does not invent a price. Switch to
   `gpt-3.5-turbo`, set chat framing to 3500 and output reserve to 550 to see
   how an output reservation can make input overflow. Older model profiles are
   references, not a claim that the provider still serves them.

## Regression tests and budget gate

```sh
pip install httpx==0.29.0
cd backend
python -m unittest discover -s tests -v
python budget_check.py ../frontend/src/fixtures/prompt-budget.json --max-input-tokens 100
```

The gate exits **1** if input exceeds the supplied budget or reserved output pushes
the total beyond the context window. It exits **2** for invalid input or when a
proxy estimate is used without `--allow-proxy`. A threshold of 1 instead of 100
makes the supplied fixture fail. Run the command in any CI job where prompt
changes should be checked.

## What the counts mean

- **Local text tokenization** uses the catalog encoding for each section. It is
  not an exact measurement of a provider request. Supply a chat-framing
  allowance for message wrappers, and treat provider serialization as an
  additional source of uncertainty.
- **Proxy estimate** uses a reference tokenizer where no provider tokenizer is
  integrated. The tool does not claim that a prompt at the boundary will fit.
- **Estimated input cost** uses the catalog's uncached per-million-input-token
  rate when a source is available. It excludes output, caching and other fees.
- For overflow, the calculation orders framing, prompt, retrieval and tool
  schemas. Each section's tail is decoded in one batch, with a note when the
  cut falls inside a Unicode character.
