import type { Verdict } from '../api'
import { VERDICT } from '../format'
import { useTip, type TipLine } from './Tip'

export interface BarRow { name: string; value: number; weak?: boolean; tip: TipLine[] }

/** Bars from zero, all on one scale. */
export function Bars({ rows, max, show }: { rows: BarRow[]; max?: number; show: (x: number) => string }) {
  const tip = useTip(), hi = max ?? Math.max(...rows.map(r => r.value))
  return <div>{rows.map(r => (
    <div className="row" key={r.name} {...tip(r.name, r.tip)}>
      <span className="row-name">{r.name}</span>
      <span className="plot"><i className={`bar ${r.weak ? 'weak' : ''}`} style={{ left: 0, width: `${(100 * r.value) / hi}%` }} /><i className="zero" style={{ left: 0 }} /></span>
      <span className="row-value">{show(r.value)}</span>
    </div>))}
  </div>
}

export function Badge({ verdict }: { verdict: Verdict | null }) {
  const v = VERDICT[verdict ?? 'running']
  return <span className={`badge ${v.look}`}><i aria-hidden="true">{v.sign}</i>{v.short}</span>
}

export const AXIS = { tickLine: false, tick: { fill: 'var(--ink-2)', fontSize: 12 } } as const
export const Message = ({ text }: { text: string }) => <p className="message" role="alert">{text}</p>
