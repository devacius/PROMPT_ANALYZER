import { useEffect, useState } from 'react'
import demo from './fixtures/prompt-budget.json'
import './App.css'

const fields = { prompt: 'Prompt', retrieval: 'Retrieved context', tools: 'Tool schemas (JSON)' }
const sections = { ...fields, framing: 'Chat framing' }
const empty = { prompt: '', retrieval: '', tools: '' }
const api = import.meta.env.VITE_PUBLIC_BACKEND_URL ?? ''

async function request(path, options) {
  const res = await fetch(api + path, options)
  const data = await res.json()
  if (!res.ok) {
    const detail = data.detail
    throw new Error(Array.isArray(detail)
      ? detail.map((item) => `${item.loc.at(-1)}: ${item.msg}`).join('; ')
      : detail || 'The analyzer could not process this request.')
  }
  return data
}

function Editor({ title, data, onChange, disabled }) {
  return <fieldset disabled={disabled}>
    <legend>{title}</legend>
    {Object.entries(fields).map(([key, label]) => (
      <label key={key}>{label}
        <textarea rows={key === 'prompt' ? 5 : 3} value={data[key]}
          onChange={(e) => onChange({ ...data, [key]: e.target.value })} />
      </label>
    ))}
  </fieldset>
}

const format = (n) => n.toLocaleString('en-US', { maximumFractionDigits: 2 })
const usd = (n) => n == null ? 'Not in catalog' : `$${n.toFixed(6)}`
const delta = (n) => `${n > 0 ? '+' : ''}${format(n)}`

function Result({ name, result }) {
  const { count_method, encoding, counts, headroom, overflow_sections } = result
  return <section aria-label={name}>
    <h2>{name}</h2>
    <p>{count_method === 'proxy' ? `Proxy estimate (${encoding}); not the provider tokenizer.`
      : `Local text tokenization (${encoding}); not a provider-verified request count.`}</p>
    <dl>
      {Object.entries(sections).map(([key, value]) => (
        <div key={key}><dt>{value}</dt><dd>{format(counts[key])}</dd></div>
      ))}
      <div><dt>Total input tokens</dt><dd>{format(result.token_count)}</dd></div>
      <div><dt>Reserved output</dt><dd>{format(result.reserved_output)}</dd></div>
      <div><dt>Context usage</dt><dd>{format(result.context_usage_pct)}%</dd></div>
      <div><dt>{headroom < 0 ? 'Over budget' : 'Remaining headroom'}</dt><dd>{format(Math.abs(headroom))} tokens</dd></div>
      <div><dt>Estimated input cost</dt><dd>{usd(result.input_cost_usd)}</dd></div>
    </dl>
    {Object.entries(overflow_sections).map(([key, entry]) => (
      <details key={key}><summary>{sections[key]} overflow ({entry.tokens} tokens)</summary>
        {entry.partial_character_omitted && <p>A partial character at the boundary was omitted from this preview.</p>}
        <pre>{entry.text}</pre>
      </details>
    ))}
  </section>
}

export default function App() {
  const [catalog, setCatalog] = useState(null)
  const [model, setModel] = useState('')
  const [before, setBefore] = useState(empty)
  const [after, setAfter] = useState(empty)
  const [compare, setCompare] = useState(false)
  const [framing, setFraming] = useState(0)
  const [reserve, setReserve] = useState(512)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [results, setResults] = useState([])
  useEffect(() => {
    const controller = new AbortController()
    request('/api/models', { signal: controller.signal })
      .then((data) => {
        setCatalog(data)
        setModel(Object.keys(data.models)[0])
      })
      .catch((err) => { if (err.name !== 'AbortError') setError('Could not load the model catalog. Check the API and reload.') })
    return () => controller.abort()
  }, [])

  async function analyze(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    setResults([])
    try {
      const analyses = await Promise.all((compare ? [before, after] : [before]).map((input) =>
        request('/api/tokenize', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ ...input, model, framing_tokens: Number(framing), reserve_output: Number(reserve) }),
        }),
      ))
      setResults(analyses)
    } catch (err) {
      setError(err.message || 'Could not analyze this prompt.')
    } finally {
      setBusy(false)
    }
  }

  const [a, b] = results
  const selected = catalog?.models[model]
  return <main>
    <h1>Prompt Analyzer</h1>
    <p>Compare prompt versions and see what uses your context window before you ship.</p>
    <form onSubmit={analyze} onChange={() => setResults([])}>
      <fieldset disabled={busy} className="settings">
        <label>Model (reference profile)
          <select value={model} onChange={(e) => setModel(e.target.value)}>
            {!catalog && <option value="">Loading catalog…</option>}
            {Object.entries(catalog?.models ?? {}).map(([id, spec]) =>
              <option key={id} value={id}>{id}{spec.method === 'proxy' ? ' (proxy estimate)' : ''}</option>)}
          </select>
        </label>
        <label>Chat framing allowance
          <input type="number" min="0" max="2000000" step="1" value={framing} onChange={(e) => setFraming(e.target.value)} required />
        </label>
        <label>Reserved output tokens
          <input type="number" min="0" max={selected ? selected.max_output ?? selected.context_window - 1 : undefined} step="1" value={reserve} onChange={(e) => setReserve(e.target.value)} required />
        </label>
        <label className="check"><input type="checkbox" checked={compare} onChange={(e) => setCompare(e.target.checked)} /> Compare two versions</label>
        <button type="button" onClick={() => { setBefore(demo.before); setAfter(demo.after); setCompare(true); setFraming(12); setReserve(512); setResults([]) }}>Load sample</button>
      </fieldset>
      <div className="columns">
        <Editor disabled={busy} title={compare ? 'Version 1' : 'Your input'} data={before} onChange={setBefore} />
        {compare && <Editor disabled={busy} title="Version 2" data={after} onChange={setAfter} />}
      </div>
      <button type="submit" disabled={busy || !model}>{busy ? 'Analyzing…' : compare ? 'Compare budgets' : 'Check context usage'}</button>
    </form>
    {error && <p role="alert">{error}</p>}
    <div aria-live="polite">
      <div className="columns">
        {a && <Result name={b ? 'Version 1 budget' : 'Context budget'} result={a} />}
        {b && <Result name="Version 2 budget" result={b} />}
      </div>
      {b && <section aria-label="Budget change">
        <h2>Version 2 minus Version 1</h2>
        <dl>
          {Object.entries(sections).map(([key, label]) => (
            <div key={key}><dt>{label}</dt><dd>{delta(b.counts[key] - a.counts[key])} tokens</dd></div>
          ))}
          <div><dt>Headroom</dt><dd>{delta(b.headroom - a.headroom)} tokens</dd></div>
          {b.input_cost_usd != null && <div><dt>Estimated input cost</dt><dd>{(b.input_cost_usd < a.input_cost_usd ? "−" : "+") + usd(Math.abs(b.input_cost_usd - a.input_cost_usd))}</dd></div>}
        </dl>
      </section>}
    </div>
    <footer>Catalog v{catalog?.version ?? '…'}. Input costs exclude output, caching and provider fees. {selected?.source && <a href={selected.source}>Model reference</a>}</footer>
  </main>
}
