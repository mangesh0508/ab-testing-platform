import { useState } from 'react'
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { call, useApi, type Detail, type Truth } from '../api'
import { CHANGE, METRIC, TRUTH, VERDICT, pct, points, wasRight, whole } from '../format'
import { Card } from '../parts/Card'
import { AXIS, Message } from '../parts/Marks'
import { Tile } from '../parts/Tile'
import { TipBody } from '../parts/Tip'

const CHOICES: [string, string][] = [['secret', 'Keep it secret from me'], ['same', 'No real difference'], ['better', 'B is really better'], ['worse', 'B is really worse'], ['broken', 'B’s page sometimes fails']]
const range = (t: { low: number; high: number }) => `${points(t.low).replace(' points', '')} to ${points(t.high)}`

export function explain(t: Detail): string {
  const seen = t.counts.an + t.counts.bn, r = t.result
  switch (t.verdict) {
    case 'launch': return `B did better, and the whole plausible range, ${range(r!)}, is above zero.`
    case 'keep': return `B did worse, and the whole plausible range, ${range(r!)}, is below zero.`
    case 'no difference': return `All ${whole(2 * t.planned)} planned visitors have come, and zero is still inside the plausible range, ${range(r!)}. A real difference of ${points(t.min_effect)} would have been found about four times out of five.`
    case 'broken split': return `Visitors should land in A and B equally often, but ${whole(t.counts.an)} were counted in A and ${whole(t.counts.bn)} in B. Something loses visitors, so the two groups are no longer alike and their rates cannot be compared. Find the fault, then start again.`
    case 'stopped': return 'You ended the test before there was enough evidence. The numbers below are not a result.'
    default: return !seen ? 'No visitors yet. Send simulated visitors, or open the shop and click through it yourself.'
      : !r ? 'Too few visitors to say anything yet.' : `Zero is still inside the plausible range, ${range(r)}. You can look as often as you like: this rule allows for it.`
  }
}

function Chart({ t }: { t: Detail }) {
  const rows = t.history.map(p => ({ ...p, band: [p.low, p.high] as [number, number] }))
  const last = rows.at(-1)!, edge = Math.max(2.5 * t.min_effect, 1.3 * Math.abs(last.low), 1.3 * Math.abs(last.high))
  const step = [0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5].find(s => edge / s <= 4) ?? 1, top = Math.ceil(edge / step) * step
  const ticks = Array.from({ length: 2 * Math.round(top / step) + 1 }, (_, i) => (i - Math.round(top / step)) * step)
  return (
    <Card title="How the evidence built up" file={`test_${t.experiment_id}`} subtitle="Difference in rate, B minus A, in percentage points, as visitors arrived" rows={t.history.map(p => ({ ...p }))}
      columns={[{ key: 'visitors', label: 'Visitors', show: whole }, ...(['difference', 'low', 'high'] as const).map((key, i) => ({ key, label: ['Difference', 'Low', 'High'][i], show: (x: number) => points(x, 2) }))]}>
      <ul className="legend"><li><span className="line-key" style={{ background: 'var(--b)' }} />Difference so far</li><li><span className="range-key" style={{ background: 'color-mix(in srgb, var(--b) 25%, var(--surface))' }} />Plausible range</li></ul>
      <ResponsiveContainer width="100%" height={300}>
        <ComposedChart data={rows} margin={{ top: 8, right: 12, bottom: 4, left: 0 }} accessibilityLayer>
          <CartesianGrid vertical={false} stroke="var(--grid)" />
          <XAxis {...AXIS} dataKey="visitors" type="number" domain={[0, Math.max(2 * t.planned, last.visitors)]} tickFormatter={whole} axisLine={{ stroke: 'var(--axis)' }} />
          <YAxis {...AXIS} domain={[-top, top]} ticks={ticks} allowDataOverflow tickFormatter={y => points(y, step < 0.01 ? 1 : 0).replace(' points', '')} axisLine={false} width={44} />
          <Tooltip isAnimationActive={false} cursor={{ stroke: 'var(--ink-2)' }} content={({ active, payload }) => {
            const p = active && payload?.[0]?.payload as typeof rows[number] | undefined
            return p ? <TipBody title={`After ${whole(p.visitors)} visitors`} lines={[{ label: 'difference', value: points(p.difference), colour: 'var(--b)' }, { label: 'plausible range', value: range(p) }]} /> : null
          }} />
          <Area dataKey="band" stroke="none" fill="var(--b)" fillOpacity={0.22} isAnimationActive={false} activeDot={false} />
          <ReferenceLine y={0} stroke="var(--ink-2)" />
          <Line dataKey="difference" stroke="var(--b)" strokeWidth={2} dot={false} isAnimationActive={false} activeDot={{ r: 4, fill: 'var(--b)', stroke: 'var(--surface)', strokeWidth: 2 }} />
        </ComposedChart>
      </ResponsiveContainer>
      <p className="empty">The test ends the moment the whole range leaves zero, or when all {whole(2 * t.planned)} planned visitors have come.{t.ordinary_at !== null && t.verdict !== 'broken split' &&
        ` Someone checking an ordinary test again and again would have called this one significant after ${whole(t.ordinary_at)} visitors${t.verdict === 'no difference' ? ', although the final result shows no clear difference' : ''}.`}</p>
    </Card>
  )
}

function Revealed({ t, truth }: { t: Detail; truth: Truth }) {
  const right = t.verdict && wasRight(t.verdict, truth.kind)
  return <p>The simulation’s hidden answer: <strong>{TRUTH[truth.kind]}</strong> ({pct(truth.rate_a)} in A, {pct(truth.rate_b)} in B). {right === null ? '' : right ? 'The verdict is right.' : 'The verdict is wrong this time: a careful test is still wrong now and then.'}</p>
}

export default function TestDetail({ id }: { id: string }) {
  const [live, setLive] = useState(true), [truth, setTruth] = useState('secret'), [error, setError] = useState(''), [sure, setSure] = useState(false)
  const test = useApi<Detail>(`/api/experiments/${id}`, live ? 1000 : 0), about = useApi<{ shop: string }>('/api/about')
  const t = test.data
  if (t && t.status === 'finished' && live) setLive(false)
  if (!t) return test.error ? <><a className="back" href="#/tests">Back to all tests</a><Message text={test.error} /></> : null
  const act = (method: string, path: string, body?: unknown) => { setError(''); return call<unknown>(method, `/api/experiments/${id}${path}`, body).then(test.reload, (e: Error) => setError(e.message)) }
  const remove = () => call('DELETE', `/api/experiments/${id}`).then(() => { location.hash = '#/tests' }, (e: Error) => setError(e.message))
  const v = VERDICT[t.verdict ?? 'running'], c = t.counts, r = t.result, seen = c.an + c.bn, shop = about.data?.shop
  const does = t.metric === 'basket' ? 'added to basket' : 'bought'
  return (
    <div className="page">
      <a className="back" href="#/tests">Back to all tests</a>
      <div className="intro"><h1>{t.name}</h1><p>Version B: {CHANGE[t.change].toLowerCase()}. Success: {METRIC[t.metric].toLowerCase()}. Looking for a rise from {pct(t.baseline)} to {pct(t.baseline + t.min_effect)}.</p></div>
      {test.error && <Message text={test.error} />}
      <section className={`verdict badge-${v.look}`} aria-live="polite">
        <h2 className={`badge ${v.look}`} style={{ whiteSpace: 'normal' }}><i aria-hidden="true">{v.sign}</i>{v.title}</h2>
        <p>{explain(t)}</p>
        {t.truth && <Revealed t={t} truth={t.truth} />}
        {t.status === 'running' && <div className="meter-track" role="progressbar" aria-label="Visitors so far" aria-valuemin={0} aria-valuemax={2 * t.planned} aria-valuenow={seen}><i style={{ width: `${Math.min(100, (50 * seen) / t.planned)}%` }} /></div>}
        {!t.example && <div className="actions">
          {t.status === 'running' && <>
            {!t.simulated && <label className="field" style={{ gridAutoFlow: 'column', alignItems: 'center' }}>Real answer<select value={truth} onChange={e => setTruth(e.target.value)}>{CHOICES.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></label>}
            <button type="button" className="primary" onClick={() => act('POST', '/simulate', { truth })}>{t.simulated ? 'Send more visitors' : 'Send simulated visitors'}</button>
            {shop && <a className="button" href={`${shop}/?test=${t.experiment_id}`} target="_blank" rel="noreferrer">Visit the shop yourself</a>}
            <button type="button" onClick={() => act('POST', '/stop')}>Stop early</button></>}
          <button type="button" className="push" onClick={() => (sure ? remove() : setSure(true))} onBlur={() => setSure(false)}>{sure ? 'Delete for good?' : 'Delete'}</button>
          {error && <p className="problem" role="alert">{error}</p>}
        </div>}
      </section>
      <dl className="tiles">
        <Tile label="Version A" value={c.an ? pct(c.ax / c.an) : '–'} note={`${whole(c.ax)} of ${whole(c.an)} visitors ${does}`} />
        <Tile label="Version B" value={c.bn ? pct(c.bx / c.bn) : '–'} note={`${whole(c.bx)} of ${whole(c.bn)} visitors ${does}`} />
        <Tile label="Difference, B minus A" value={r ? points(r.difference) : '–'} note={r ? `plausible range ${range(r)}` : 'needs at least 100 visitors in each version'} />
        <Tile label="Visitor split" value={seen ? `${pct(c.an / seen)} / ${pct(c.bn / seen)}` : '–'} note={!seen ? 'should be close to 50 / 50' : t.verdict === 'broken split' ? 'far too uneven to be chance' : 'close enough to 50 / 50'} />
      </dl>
      {t.history.length > 1 && <Chart t={t} />}
      {shop && <footer><p>See the two pages: <a href={`${shop}/?test=${t.experiment_id}&preview=A`} target="_blank" rel="noreferrer">version A</a>, <a href={`${shop}/?test=${t.experiment_id}&preview=B&show=${t.change}`} target="_blank" rel="noreferrer">version B</a>. Previews are not counted.</p></footer>}
    </div>
  )
}
