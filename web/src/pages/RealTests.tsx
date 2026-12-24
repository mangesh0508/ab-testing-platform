import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useApi, type ArchivePage, type ArchiveTest, type Findings, type Result } from '../api'
import { day, month, pct, signedPct, whole, type Row } from '../format'
import { Card } from '../parts/Card'
import { AXIS, Bars, Message } from '../parts/Marks'
import { Tile } from '../parts/Tile'
import { TipBody, useTip } from '../parts/Tip'

const CHANGED: Record<string, string> = { headline: 'Headline', image: 'Image', both: 'Headline and image', 'other text': 'Only the summary or other text' }
const RESULT: Record<Result, string> = { 'clear difference': 'Clear difference', 'no clear difference': 'No clear difference', 'broken split': 'Broken split', 'one version': 'One version only' }

function Splits({ split }: { split: Findings['split'] }) {
  const rows = split.months.map(m => ({ ...m, share: m.broken / m.tests, faulty: m.month >= '2013-07' && m.month <= '2013-12' }))
  return (
    <Card title="For six months, visitors were not split fairly" file="broken_splits" rows={rows.map(({ month, tests, broken, share }) => ({ month, tests, broken, share }))}
      subtitle="Share of tests whose versions got clearly unequal numbers of visitors, by month"
      columns={[{ key: 'month', label: 'Month', show: month }, { key: 'tests', label: 'Tests', show: whole }, { key: 'broken', label: 'Broken', show: whole }, { key: 'share', label: 'Share', show: (x: number) => pct(x) }]}>
      <ResponsiveContainer width="100%" height={230}>
        <BarChart data={rows} margin={{ top: 8, right: 4, bottom: 0, left: 0 }} barCategoryGap={2} accessibilityLayer>
          <CartesianGrid vertical={false} stroke="var(--grid)" />
          <XAxis {...AXIS} dataKey="month" ticks={['2013-01', '2013-07', '2014-01', '2014-07', '2015-01']} tickFormatter={month} interval={0} axisLine={{ stroke: 'var(--axis)' }} />
          <YAxis {...AXIS} domain={[0, 1]} ticks={[0, 0.5, 1]} tickFormatter={y => pct(y, 0)} axisLine={false} width={44} />
          <Tooltip isAnimationActive={false} cursor={{ fill: 'var(--wash)' }} content={({ active, payload }) => {
            const p = active && payload?.[0]?.payload as typeof rows[number] | undefined
            return p ? <TipBody title={month(p.month)} lines={[{ label: 'broken', value: pct(p.share), colour: 'var(--a)' }, { label: 'tests', value: whole(p.tests) }]} /> : null
          }} />
          <Bar dataKey="share" radius={[4, 4, 0, 0]} isAnimationActive={false} minPointSize={1}>{rows.map(r => <Cell key={r.month} fill={r.faulty ? 'var(--a)' : 'var(--quiet)'} />)}</Bar>
        </BarChart>
      </ResponsiveContainer>
      <p className="empty">The archive’s authors found this fault in 2024 and advise against using tests from 25 June 2013 to 10 January 2014. This check finds the same months on its own: {pct(split.inside, 0)} of tests inside that period fail, {pct(split.outside)} outside. The findings on this page leave those tests out.</p>
    </Card>
  )
}

function Curse({ c }: { c: Findings['curse'] }) {
  const pair = (a: number, b: number) => [
    { name: 'When picked', value: a, weak: true, tip: [{ label: 'above the test’s average', value: signedPct(a) }] },
    { name: 'On other visitors', value: b, tip: [{ label: 'above the test’s average', value: signedPct(b) }] }]
  return (
    <Card title="Half of a winner’s lead is luck" file="winners_curse" subtitle="How far the best version was above its test’s average click rate, first on the visitors used to pick it, then on others"
      rows={[{ tests: 'All tests', when_picked: c.looks, on_other_visitors: c.holds }, { tests: 'Tests that looked significant', when_picked: c.looks_clear, on_other_visitors: c.holds_clear }]}
      columns={[{ key: 'tests', label: 'Tests' }, { key: 'when_picked', label: 'When picked', show: (x: number) => signedPct(x) }, { key: 'on_other_visitors', label: 'On other visitors', show: (x: number) => signedPct(x) }]}>
      <div className="pairs">
        <h3>All tests</h3><Bars rows={pair(c.looks, c.holds)} max={c.looks_clear} show={x => signedPct(x, 0)} />
        <h3>Only tests that looked significant</h3><Bars rows={pair(c.looks_clear, c.holds_clear)} max={c.looks_clear} show={x => signedPct(x, 0)} />
      </div>
      <p className="empty">Each version’s visitors were dealt into two random halves: one to pick the winner, one to measure it again. The version that comes first is usually good and also lucky, and luck does not repeat.</p>
    </Card>
  )
}

function Headlines({ rows }: { rows: Findings['headlines'] }) {
  const tip = useTip(), sorted = [...rows].sort((a, b) => b.checked.ratio - a.checked.ratio)
  const at = (r: number) => (100 * (r - 0.88)) / 0.22
  return (
    <Card title="Numbers in a headline helped, questions hurt" file="headlines" subtitle="Change in click rate when a headline has the feature, against other headlines in the same test with the same image"
      rows={sorted.map(h => ({ feature: h.feature, first_look: h.found.ratio - 1, checked: h.checked.ratio - 1, low: h.checked.low - 1, high: h.checked.high - 1, tests: h.checked.tests, holds: h.holds ? 'yes' : 'no' }))}
      columns={[{ key: 'feature', label: 'Feature' }, ...(['first_look', 'checked', 'low', 'high'] as const).map((key, i) => ({ key, label: ['First look', 'Checked', 'Low', 'High'][i], show: (x: number) => signedPct(x) })), { key: 'tests', label: 'Tests', show: whole }, { key: 'holds', label: 'Holds' }]}>
      <ul className="legend"><li><span className="dot" style={{ background: 'var(--a)' }} />Holds on tests it was not found on</li><li><span className="dot hollow" />Not confirmed</li></ul>
      {sorted.map(h => (
        <div className="row" key={h.feature} {...tip(h.feature, [{ label: 'on the checking tests', value: signedPct(h.checked.ratio - 1) }, { label: '95% interval', value: `${signedPct(h.checked.low - 1)} to ${signedPct(h.checked.high - 1)}` },
          { label: 'on the first tests', value: signedPct(h.found.ratio - 1) }, { label: 'checking tests', value: whole(h.checked.tests) }])}>
          <span className="row-name">{h.feature}</span>
          <span className="plot"><i className="zero" style={{ left: `${at(1)}%` }} /><i className="link" style={{ left: `${at(h.checked.low)}%`, width: `${at(h.checked.high) - at(h.checked.low)}%` }} />
            <i className={`dot ${h.holds ? '' : 'hollow'}`} style={{ left: `${at(h.checked.ratio)}%`, ...(h.holds && { background: 'var(--a)' }) }} /></span>
          <span className="row-value">{signedPct(h.checked.ratio - 1)}</span>
        </div>))}
      <div className="row axis" aria-hidden="true"><span /><span className="plot">{[0.9, 1, 1.1].map(r => <span key={r} style={{ left: `${at(r)}%` }}>{r === 1 ? 'no change' : signedPct(r - 1, 0)}</span>)}</span><span /></div>
      <p className="empty">The ideas were formed on 15% of the tests and checked on the other 85%. Editors chose which headlines to write, so a feature may travel with others that matter.</p>
    </Card>
  )
}

function OneTest({ id, close }: { id: string; close: () => void }) {
  const t = useApi<ArchiveTest>(`/api/archive/${encodeURIComponent(id)}`)
  if (t.error) return <Message text={t.error} />
  if (!t.data) return null
  const d = t.data, best = Math.max(...d.rows.map(r => r.rate), 1e-9), twins = new Set(d.rows.map(r => r.headline)).size === 1
  const why = { 'clear difference': 'The versions really differ in clicks, even allowing for the thousands of tests in the archive.', 'no clear difference': 'The differences are small enough to be luck.',
    'broken split': 'The versions got clearly unequal numbers of visitors, so their click rates cannot be compared safely.', 'one version': 'There was nothing to compare.' }[d.result]
  return (
    <Card title={d.title || 'Test without a headline'} subtitle={`${day(d.created_on)}. ${RESULT[d.result]}: ${why}`} file={`test_${d.test_id}`} close={close} columns={[]}
      rows={d.rows.map(({ number, headline, summary, visitors, clicks, rate, chosen }) => ({ number, headline, summary, visitors, clicks, rate, chosen_by_editors: chosen ? 'yes' : 'no' }) as Row)}>
      {d.faulty_period && <p className="empty">This test ran in the period the authors advise against.</p>}
      <div className="table-scroll list" tabIndex={0} role="region" aria-label="Versions of this test">
        <table>
          <thead><tr><th scope="col">{twins ? 'Summary (the headline was the same)' : 'Headline'}</th><th scope="col">Image</th><th scope="col" className="num">Visitors</th><th scope="col" className="num">Clicks</th><th scope="col">Click rate</th></tr></thead>
          <tbody>{d.rows.map(r => (
            <tr key={r.number}><td className="wrap">{(twins ? r.summary : r.headline) || 'Not recorded'}{r.chosen && <small> (chosen by the editors)</small>}</td>
              <td>{r.image_id ? `Image ${[...new Set(d.rows.map(x => x.image_id))].indexOf(r.image_id) + 1}` : '–'}</td><td className="num">{whole(r.visitors)}</td><td className="num">{whole(r.clicks)}</td>
              <td><i className="cell-bar" style={{ width: `${(90 * r.rate) / best}px` }} />{pct(r.rate, 2)}</td></tr>))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function Search() {
  const [words, setWords] = useState(''), [result, setResult] = useState(''), [changed, setChanged] = useState(''), [page, setPage] = useState(1), [open, setOpen] = useState<string | null>(null)
  const q = new URLSearchParams({ words, result, changed, page: String(page) })
  const found = useApi<ArchivePage>(`/api/archive?${q}`, 0, 250), d = found.data
  const filter = (set: (v: string) => void) => (e: { target: { value: string } }) => { set(e.target.value); setPage(1) }
  return (
    <>
      <Card title="Look up a real test" subtitle="Search all 32,487 tests by words in their headlines, then open one" file="upworthy_tests" columns={[]} stale={found.loading && !!d}
        rows={(d?.rows ?? []).map(r => ({ test_id: r.test_id, date: r.created_on, title: r.title, changed: r.changed, versions: r.versions, visitors: r.visitors, clicks: r.clicks, best_vs_average: r.lift, result: r.result }))}>
        <div className="fields">
          <label className="field">Words in a headline<input type="search" value={words} maxLength={100} placeholder="for example: school lunch" onChange={filter(setWords)} /></label>
          <label className="field">Result<select value={result} onChange={filter(setResult)}><option value="">All results</option>{Object.entries(RESULT).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label className="field">What was changed<select value={changed} onChange={filter(setChanged)}><option value="">Anything</option>{Object.entries(CHANGED).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        </div>
        {found.error ? <p className="empty problem">{found.error}</p> : d && (d.rows.length ? <>
          <div className="table-scroll list" tabIndex={0} role="region" aria-label="Tests found" style={{ marginTop: 14 }}>
            <table>
              <thead><tr><th scope="col">First headline</th><th scope="col">Date</th><th scope="col" className="num">Versions</th><th scope="col" className="num">Visitors</th><th scope="col" className="num">Best against average</th><th scope="col">Result</th></tr></thead>
              <tbody>{d.rows.map(r => (
                <tr key={r.test_id}><td className="wrap"><button type="button" className="linkish" aria-expanded={open === r.test_id} onClick={() => setOpen(open === r.test_id ? null : r.test_id)}>{r.title || 'Not recorded'}</button></td>
                  <td>{day(r.created_on)}</td><td className="num">{r.versions}</td><td className="num">{whole(r.visitors)}</td><td className="num">{r.lift === null ? '–' : signedPct(r.lift, 0)}</td><td>{RESULT[r.result]}</td></tr>))}
              </tbody>
            </table>
          </div>
          <div className="pager"><button type="button" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button><span>Page {whole(d.page)} of {whole(d.pages)} ({whole(d.total)} tests)</span>
            <button type="button" disabled={page >= d.pages} onClick={() => setPage(page + 1)}>Next</button></div>
        </> : <p className="empty">No test matches. Try fewer words or another result.</p>)}
      </Card>
      {open && <OneTest key={open} id={open} close={() => setOpen(null)} />}
    </>
  )
}

export default function RealTests() {
  const f = useApi<Findings>('/api/findings')
  if (f.error) return <Message text={f.error} />
  if (!f.data) return null
  const { size, split, often, curse, headlines } = f.data
  return (
    <div className="page">
      <div className="intro">
        <h1>About one real test in three found a clear difference, and winners look twice as good as they are</h1>
        <p>{whole(size.tests)} headline and image tests that the news site Upworthy ran from {month(size.from.slice(0, 7))} to {month(size.to.slice(0, 7))}</p>
      </div>
      <dl className="tiles">
        <Tile label="Tests that can be trusted" value={whole(often.tests)} note={`of ${whole(size.tests)}; the rest had an unfair split or ran in the faulty months`} />
        <Tile label="Found a clear difference" value={pct(often.clear / often.tests, 0)} note={`${whole(often.clear)} tests, allowing for luck across all of them`} />
        <Tile label="Visitors per version" value={whole(often.median_visitors)} note={`in a typical test; ${pct(often.rate)} of all visitors clicked`} />
        <Tile label="Smallest lift it could find" value={signedPct(often.smallest_lift, 0)} note="reliably, in a typical test: smaller wins were easily missed" />
      </dl>
      <div className="grid-2"><Curse c={curse} /><Splits split={split} /></div>
      <div className="grid-2">
        <Headlines rows={headlines} />
        <Card title="Changing the headline mattered most" subtitle="Share of tests with a clear difference, by what was changed" file="what_was_changed" rows={often.kinds.map(k => ({ ...k }))}
          columns={[{ key: 'changed', label: 'Changed', show: (k: string) => CHANGED[k] }, { key: 'tests', label: 'Tests', show: whole }, { key: 'clear', label: 'Clear difference', show: (x: number) => pct(x) }]}>
          <Bars show={x => pct(x, 0)} rows={[...often.kinds].sort((a, b) => b.clear - a.clear).map(k => ({ name: CHANGED[k.changed], value: k.clear, tip: [{ label: 'clear difference', value: pct(k.clear) }, { label: 'tests', value: whole(k.tests) }] }))} />
          <p className="empty">“Clear” allows for the number of tests. With an ordinary 5% rule, {whole(often.looks_significant)} tests would look significant, and about {whole(often.expected_by_luck)} would do so by luck alone if no version ever mattered.</p>
        </Card>
      </div>
      <Search />
      <footer><p>Data: The Upworthy Research Archive, by J. Nathan Matias, Kevin Munger, Marianne Aubin Le Quere and Charles Ebersole (2021), <a href="https://doi.org/10.1038/s41597-021-00934-7">Scientific Data</a>, under the <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> licence. The results here are my own calculations.</p></footer>
    </div>
  )
}
