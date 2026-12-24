import type { Change, Metric, Truth, Verdict } from './api'

const minus = (s: string) => s.replace('-', '−')
export const pct = (x: number, digits = 1) => minus(`${(100 * x).toFixed(digits)}%`)
export const whole = (x: number) => minus(Math.round(x).toLocaleString('en-US'))
const plus = (x: number, s: string) => (x > 0 && /[1-9]/.test(s) ? `+${s}` : /[1-9]/.test(s) ? s : s.replace('−', ''))
export const signedPct = (x: number, digits = 1) => plus(x, pct(x, digits))
/** A difference between two rates: percentage points, never percent. */
export const points = (x: number, digits = 1) => { const s = minus((100 * x).toFixed(digits)); return `${plus(x, s)} points` }
export const day = (iso: string) => new Date(iso.length === 10 ? `${iso}T00:00:00Z` : iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })
export const month = (ym: string) => new Date(`${ym}-01T00:00:00Z`).toLocaleDateString('en-GB', { month: 'short', year: 'numeric', timeZone: 'UTC' })

export type Row = Record<string, string | number | null>
export function toCsv(rows: Row[]): string {
  if (!rows.length) return ''
  const cell = (v: string | number | null) => {
    // A cell that starts like a formula would run in Excel; a leading apostrophe keeps it text
    const s = v === null ? '' : typeof v === 'string' && /^[=+\-@\t\r]/.test(v) ? `'${v}` : String(v)
    return /[",\n\r]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s
  }
  const cols = Object.keys(rows[0])
  return [cols.join(','), ...rows.map(r => cols.map(c => cell(r[c])).join(','))].join('\n')
}

// ---------- the words of the app ----------
export const CHANGE: Record<Change, string> = { button: 'Green button instead of blue', delivery: 'Free delivery message', reviews: 'Customer reviews on the page', price: 'Old price crossed out' }
export const METRIC: Record<Metric, string> = { basket: 'Adds to basket', purchase: 'Buys' }
export const VERDICT: Record<Verdict | 'running', { sign: string; look: 'good' | 'bad' | 'quiet'; short: string; title: string }> = {
  launch: { sign: '✓', look: 'good', short: 'Launch B', title: 'Launch B: it is really better' },
  keep: { sign: '✕', look: 'bad', short: 'Keep A', title: 'Keep A: B is really worse' },
  'no difference': { sign: '=', look: 'quiet', short: 'No clear difference', title: 'No clear difference: choose for other reasons' },
  'broken split': { sign: '!', look: 'bad', short: 'Broken split', title: 'Broken split: do not trust this test' },
  stopped: { sign: '■', look: 'quiet', short: 'Stopped early', title: 'Stopped early: no verdict' },
  running: { sign: '…', look: 'quiet', short: 'Collecting', title: 'Keep collecting' },
}
export const TRUTH: Record<Truth['kind'], string> = {
  same: 'both versions were equally good', better: 'B really was better', worse: 'B really was worse', broken: 'B’s page failed for 1 visitor in 10 before it could be counted',
}

/** Was the app right? Only simulated tests have a known answer. */
export function wasRight(verdict: Verdict, kind: Truth['kind']): boolean | null {
  if (verdict === 'stopped') return null
  return verdict === { same: 'no difference', better: 'launch', worse: 'keep', broken: 'broken split' }[kind]
}
