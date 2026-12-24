import { useCallback, useEffect, useState } from 'react'

export type Verdict = 'launch' | 'keep' | 'no difference' | 'broken split' | 'stopped'
export type Metric = 'basket' | 'purchase'
export type Change = 'button' | 'delivery' | 'reviews' | 'price'
export interface Truth { kind: 'same' | 'better' | 'worse' | 'broken'; rate_a: number; rate_b: number; lost_b: number }
export interface Experiment {
  experiment_id: number; name: string; change: Change; metric: Metric; baseline: number; min_effect: number; planned: number
  status: 'running' | 'finished'; verdict: Verdict | null; created_at: string; finished_at: string | null
  example: boolean; simulated: boolean; truth: Truth | null
}
export interface Point { visitors: number; difference: number; low: number; high: number }
export interface Detail extends Experiment {
  counts: { an: number; ax: number; bn: number; bx: number }
  result: { rate_a: number; rate_b: number; difference: number; low: number; high: number; p_value: number; share: number } | null
  split_evidence: number; history: Point[]; ordinary_at: number | null
}
export interface Effect { tests: number; ratio: number; low: number; high: number; p: number; p_holm?: number }
export interface Findings {
  size: { tests: number; versions: number; visitors: number; from: string; to: string }
  split: { months: { month: string; tests: number; broken: number }[]; inside: number; inside_tests: number; outside: number; outside_tests: number; faulty_share: number }
  often: { tests: number; looks_significant: number; clear: number; expected_by_luck: number; median_visitors: number; rate: number; smallest_lift: number; kinds: { changed: string; tests: number; clear: number }[] }
  curse: { tests: number; repeats: number; looks: number; holds: number; looks_clear: number; holds_clear: number }
  headlines: { feature: string; found: Effect; checked: Effect; holds: boolean }[]
  twins: Record<'identical' | 'same_but_share_text', { groups: number; differ: number }>
  proof: {
    tests: number; looks: number; baseline: number; effect: number; planned: number; planned_ordinary: number; peeking: { looks: number; ordinary: number }[]
    app_false_alarm: number; app_finds: number; average_share: number; observed_when_found: number; observed_when_early: number; early: number; split_false_alarm: number; split_finds: number
  }
}
export type Result = 'clear difference' | 'no clear difference' | 'broken split' | 'one version'
export interface ArchiveRow { test_id: string; created_on: string; title: string; changed: string; versions: number; visitors: number; clicks: number; lift: number | null; result: Result; faulty_period: boolean }
export interface ArchivePage { total: number; pages: number; page: number; rows: ArchiveRow[] }
export interface ArchiveTest extends Omit<ArchiveRow, 'rows'> {
  p_value: number | null; q_value: number | null; split_p: number | null
  rows: { number: number; headline: string; summary: string; image_id: string; visitors: number; clicks: number; rate: number; chosen: boolean }[]
}

const LOCAL = typeof location === 'undefined' || ['localhost', '127.0.0.1'].includes(location.hostname)
export const OFFLINE = LOCAL ? 'The server is not answering. Start it with: python start.py'
  : 'The server is not answering. It sleeps when nobody uses it and needs about a minute to wake up. Please reload the page shortly.'

export async function call<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let r: Response
  try {
    r = await fetch(path, { method, signal, ...(body === undefined ? {} : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }) })
  } catch (e) {
    if (signal?.aborted) throw e
    throw new Error(OFFLINE)
  }
  if (r.status === 204) return undefined as T
  if (r.ok) return r.json()
  throw new Error(problem(r.status, await r.json().then(j => j.detail, () => undefined)))
}

/** The server's own words when it gives any; otherwise something a person can act on. */
export function problem(status: number, detail: unknown): string {
  if (typeof detail === 'string') return detail
  if (status !== 422) return OFFLINE
  const field = Array.isArray(detail) ? detail[0]?.loc?.at(-1) : undefined
  return ({ name: 'The name needs at least 3 letters or numbers.', password: 'The password needs at least 8 characters.',
    baseline: 'The current rate must be between 0.5% and 90%.', effect: 'The difference must be between 0.1 and 50 points.', min_effect: 'The difference must be between 0.1 and 50 points.' } as Record<string, string>)[field] ?? 'The server refused these values.'
}

export interface Loaded<T> { data?: T; error?: string; loading: boolean; reload: () => void; put: (data: T) => void }

/** Fetch when the path changes, and again every `everyMs` while that is set. The last answer stays visible meanwhile. */
export function useApi<T>(path: string | null, everyMs = 0, waitMs = 0): Loaded<T> {
  const [state, setState] = useState<{ data?: T; error?: string; loading: boolean; path?: string | null }>({ loading: true })
  const [turn, setTurn] = useState(0)
  useEffect(() => {
    if (path === null) return
    const stop = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    setState(s => ({ ...s, loading: true }))
    const load = () => call<T>('GET', path, undefined, stop.signal)
      .then(data => { if (!stop.signal.aborted) setState({ data, loading: false, path }) })
      .catch((e: Error) => { if (!stop.signal.aborted) setState(s => ({ ...s, error: e.message, loading: false })) })
      .finally(() => { if (everyMs && !stop.signal.aborted) timer = setTimeout(load, everyMs) })
    timer = setTimeout(load, waitMs)
    return () => { clearTimeout(timer); stop.abort() }
  }, [path, everyMs, waitMs, turn])
  const reload = useCallback(() => setTurn(t => t + 1), [])
  const put = useCallback((data: T) => setState({ data, loading: false }), [])
  return { ...state, reload, put }
}
