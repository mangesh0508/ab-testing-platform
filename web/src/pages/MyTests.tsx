import { useState, type FormEvent } from 'react'
import { call, useApi, type Change, type Experiment, type Metric } from '../api'
import { CHANGE, METRIC, day, pct, points, whole } from '../format'
import { Badge, Message } from '../parts/Marks'

function Door({ signedIn }: { signedIn: (name: string) => void }) {
  const [fresh, setFresh] = useState(true), [error, setError] = useState(''), [busy, setBusy] = useState(false)
  const days = useApi<{ keep_days: number | null }>('/api/about').data?.keep_days
  const go = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    setBusy(true); setError('')
    call<{ name: string }>('POST', fresh ? '/api/signup' : '/api/login', { name: f.get('name'), password: f.get('password') }).then(u => signedIn(u.name), (x: Error) => { setError(x.message); setBusy(false) })
  }
  return (
    <section className="card" aria-labelledby="door">
      <header className="card-head"><div><h2 id="door">{fresh ? 'Create an account to run your own test' : 'Log in'}</h2><p>{days ? `This is a public demo: accounts and their tests are deleted after ${days} days.` : 'Accounts live only in the database on this computer.'} Use a made-up name and a new password.</p></div></header>
      <form onSubmit={go}>
        <div className="fields">
          <label className="field">Name<input name="name" required minLength={3} maxLength={30} autoComplete="username" /></label>
          <label className="field">Password<input name="password" type="password" required minLength={fresh ? 8 : 1} maxLength={128} autoComplete={fresh ? 'new-password' : 'current-password'} /></label>
        </div>
        <div className="actions"><button className="primary" disabled={busy}>{fresh ? 'Create account' : 'Log in'}</button>
          <button type="button" onClick={() => { setFresh(!fresh); setError('') }}>{fresh ? 'I have an account' : 'Create an account instead'}</button>
          {error && <p className="problem" role="alert">{error}</p>}</div>
      </form>
    </section>
  )
}

function NewTest() {
  const [name, setName] = useState(''), [change, setChange] = useState<Change>('button'), [metric, setMetric] = useState<Metric>('basket')
  const [rate, setRate] = useState('12'), [lift, setLift] = useState('2'), [error, setError] = useState(''), [busy, setBusy] = useState(false)
  const baseline = Number(rate) / 100, effect = Number(lift) / 100, sensible = baseline >= 0.005 && baseline <= 0.9 && effect >= 0.001 && effect <= 0.5
  const plan = useApi<{ planned: number; allowed: boolean; limit: number }>(sensible ? `/api/plan?baseline=${baseline}&effect=${effect}` : null, 0, 200)
  const problem = !sensible ? 'Use a rate between 0.5% and 90%, and a difference between 0.1 and 50 points.' : plan.error
  const go = (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setError('')
    call<Experiment>('POST', '/api/experiments', { name: name || CHANGE[change], change, metric, baseline, min_effect: effect }).then(t => { location.hash = `#/tests/${t.experiment_id}` }, (x: Error) => { setError(x.message); setBusy(false) })
  }
  return (
    <section className="card" aria-labelledby="new">
      <header className="card-head"><div><h2 id="new">Plan a new test</h2><p>Decide what you want to find out before you look at any result. The app works out how many visitors that takes.</p></div></header>
      <form onSubmit={go}>
        <div className="fields">
          <label className="field">What does version B change?<select value={change} onChange={e => setChange(e.target.value as Change)}>{Object.entries(CHANGE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label className="field">Name<input value={name} onChange={e => setName(e.target.value)} minLength={3} maxLength={80} placeholder={CHANGE[change]} /></label>
          <label className="field">What counts as success?<select value={metric} onChange={e => setMetric(e.target.value as Metric)}>{Object.entries(METRIC).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label className="field">Visitors who do this today, %<input type="number" step="any" min="0.5" max="90" required value={rate} onChange={e => setRate(e.target.value)} /></label>
          <label className="field">Smallest difference worth finding, points<input type="number" step="any" min="0.1" max="50" required value={lift} onChange={e => setLift(e.target.value)} /></label>
        </div>
        <div className="actions">
          <button className="primary" disabled={busy || !sensible || !plan.data?.allowed}>Create test</button>
          {problem ? <p className="problem">{problem}</p> : plan.data && <p>{plan.data.allowed
            ? <>Needs up to <strong>{whole(plan.data.planned)} visitors per version</strong> to find a rise from {pct(baseline)} to {pct(baseline + effect)} four times out of five.</>
            : <>This needs {whole(plan.data.planned)} visitors per version, more than the demo shop’s limit of {whole(plan.data.limit)}. Look for a larger difference.</>}</p>}
          {error && <p className="problem" role="alert">{error}</p>}
        </div>
      </form>
    </section>
  )
}

function List({ title, note, rows }: { title: string; note: string; rows: Experiment[] }) {
  return (
    <section className="card" aria-label={title}>
      <header className="card-head"><div><h2>{title}</h2><p>{note}</p></div></header>
      <div className="table-scroll list" tabIndex={0} role="region" aria-label={`${title}, table`}>
        <table>
          <thead><tr><th scope="col">Test</th><th scope="col">Version B</th><th scope="col">Success</th><th scope="col" className="num">Looking for</th><th scope="col" className="num">Planned per version</th><th scope="col">Created</th><th scope="col">Verdict</th></tr></thead>
          <tbody>{rows.map(t => (
            <tr key={t.experiment_id}><td className="wrap"><a href={`#/tests/${t.experiment_id}`}>{t.name}</a></td><td>{CHANGE[t.change]}</td><td>{METRIC[t.metric]}</td><td className="num">{points(t.min_effect)}</td>
              <td className="num">{whole(t.planned)}</td><td>{day(t.created_at)}</td><td><Badge verdict={t.verdict} /></td></tr>))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

export default function MyTests({ user, known, signedIn }: { user: string | null; known: boolean; signedIn: (name: string) => void }) {
  return <Tests key={user} user={user} known={known} signedIn={signedIn} />
}

function Tests({ user, known, signedIn }: { user: string | null; known: boolean; signedIn: (name: string) => void }) {
  const all = useApi<Experiment[]>('/api/experiments')
  const mine = all.data?.filter(t => !t.example) ?? [], examples = all.data?.filter(t => t.example) ?? []
  return (
    <div className="page">
      <div className="intro"><h1>Test a change on the demo shop before you launch it</h1><p>Half the visitors see version A, half see version B. The app tells you when there is enough evidence to decide.</p></div>
      {all.error && <Message text={all.error} />}
      {known && (user ? <NewTest /> : <Door signedIn={signedIn} />)}
      {mine.length > 0 && <List title="Your tests" note="Only you can see these" rows={mine} />}
      {examples.length > 0 && <List title="Example tests" note="Four finished tests with simulated visitors: open one to see how a verdict is reached" rows={examples} />}
      <footer><p>Every visitor here is simulated, or is you clicking through the demo shop. The real tests are on the first page.</p></footer>
    </div>
  )
}
