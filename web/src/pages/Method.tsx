import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useApi, type Findings } from '../api'
import { pct, points, whole } from '../format'
import { Card } from '../parts/Card'
import { AXIS, Bars, Message } from '../parts/Marks'
import { Tile } from '../parts/Tile'
import { TipBody } from '../parts/Tip'

export default function Method() {
  const f = useApi<Findings>('/api/findings')
  if (f.error) return <Message text={f.error} />
  if (!f.data) return null
  const { proof: p, twins } = f.data, worst = p.peeking.at(-1)!.ordinary, same = twins.identical, near = twins.same_but_share_text
  return (
    <div className="page">
      <div className="intro">
        <h1>Checking an ordinary test {p.looks} times raises the chance of a false winner from 5% to {pct(worst, 0)}. This app keeps it at {pct(p.app_false_alarm, 0)}.</h1>
        <p>{whole(p.tests)} simulated tests of each kind, with the right answer known in advance</p>
      </div>
      <dl className="tiles">
        <Tile label="False winners, this app" value={pct(p.app_false_alarm)} note={`when A and B are equal, looking ${p.looks} times`} />
        <Tile label="Real winners found" value={pct(p.app_finds, 0)} note={`when B really rises from ${pct(p.baseline, 0)} to ${pct(p.baseline + p.effect, 0)}`} />
        <Tile label="Visitors needed" value={pct(p.average_share, 0)} note="of the plan, on average, because clear winners end early" />
        <Tile label="Broken splits caught" value={pct(p.split_finds, 0)} note={`when 1 in 10 of B’s visitors is lost; ${pct(p.split_false_alarm, 2)} false alarms`} />
      </dl>
      <div className="grid-2">
        <Card title="Every extra look is another chance to be fooled" file="peeking" subtitle="Chance of declaring a winner when A and B are really equal, by how often you look" rows={p.peeking.map(r => ({ ...r }))}
          columns={[{ key: 'looks', label: 'Looks' }, { key: 'ordinary', label: 'Ordinary test', show: (x: number) => pct(x) }]}>
          <ul className="legend"><li><span className="line-key" style={{ background: 'var(--b)' }} />Ordinary test, stopped at the first “significant” look</li><li><span className="line-key" style={{ background: 'var(--a)' }} />This app, however often you look (at most {pct(p.app_false_alarm)})</li></ul>
          <ResponsiveContainer width="100%" height={260}>
            <LineChart data={p.peeking} margin={{ top: 8, right: 12, bottom: 4, left: 0 }} accessibilityLayer>
              <CartesianGrid vertical={false} stroke="var(--grid)" />
              <XAxis {...AXIS} dataKey="looks" type="number" domain={[0, 100]} ticks={[1, 20, 50, 100]} tickFormatter={x => (x === 1 ? '1 look' : String(x))} axisLine={{ stroke: 'var(--axis)' }} />
              <YAxis {...AXIS} domain={[0, 0.4]} ticks={[0, 0.1, 0.2, 0.3, 0.4]} tickFormatter={y => pct(y, 0)} axisLine={false} width={44} />
              <Tooltip isAnimationActive={false} cursor={{ stroke: 'var(--ink-2)' }} content={({ active, payload }) => {
                const r = active && payload?.[0]?.payload as typeof p.peeking[number] | undefined
                return r ? <TipBody title={r.looks === 1 ? '1 look' : `${r.looks} looks`} lines={[{ label: 'false winners, ordinary test', value: pct(r.ordinary), colour: 'var(--b)' }]} /> : null
              }} />
              <ReferenceLine y={p.app_false_alarm} stroke="var(--a)" strokeWidth={2} />
              <Line dataKey="ordinary" stroke="var(--b)" strokeWidth={2} dot={{ r: 4, fill: 'var(--b)', stroke: 'var(--surface)', strokeWidth: 2 }} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
          <p className="empty">The price of looking freely: the plan is {whole(p.planned)} visitors per version instead of {whole(p.planned_ordinary)}, though most tests with a real winner end sooner.</p>
        </Card>
        <div className="stack"><Card title="A test that ends early exaggerates the win" file="early_winners" subtitle="Average difference shown at the moment B is declared the winner" columns={[{ key: 'case', label: 'Case' }, { key: 'difference', label: 'Difference', show: (x: number) => points(x) }]}
          rows={[{ case: 'The truth', difference: p.effect }, { case: 'All tests that found it', difference: p.observed_when_found }, { case: 'Ended in the first half', difference: p.observed_when_early }]}>
          <Bars show={x => points(x).replace(' points', '')} rows={[{ name: 'The truth', value: p.effect, weak: true, tip: [{ label: 'set in advance', value: points(p.effect) }] },
            { name: 'All tests that found it', value: p.observed_when_found, tip: [{ label: 'on average', value: points(p.observed_when_found) }] },
            { name: 'Tests that ended in the first half', value: p.observed_when_early, tip: [{ label: 'on average', value: points(p.observed_when_early) }, { label: 'of all tests', value: pct(p.early, 0) }] }]} />
          <p className="empty">In percentage points. The verdict “B is better” is safe, but the size of the win is not: a test ends early partly because its first visitors were lucky. Plan with the low end of the range.</p>
        </Card>
          <section className="card" aria-labelledby="people">
            <header className="card-head"><div><h2 id="people">It also holds on real people</h2><p>A check that needs no simulation</p></div></header>
            <p>Upworthy sometimes tested a version against itself. In {whole(same.groups)} such groups everything the archive recorded was identical, so a 5% test should be fooled about {whole(0.05 * same.groups)} times. It was fooled <strong>{whole(same.differ)} times</strong>.</p>
            <p className="empty">Where only the text for sharing differed, {pct(near.differ / near.groups, 0)} of {whole(near.groups)} groups differed in clicks. Either visitors saw that text, or the archive leaves something out, so read a single old test with care.</p>
          </section>
        </div>
      </div>
      <footer><p>Method: normal approximation for the difference between two rates, with a limit of 2.24 standard errors at the planned end that widens for earlier looks. The split check compares “50 to 50” with every other split and raises the alarm at odds of 1,000 to 1.</p></footer>
    </div>
  )
}
