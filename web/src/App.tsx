import { useEffect, useState } from 'react'
import { call, useApi } from './api'
import Method from './pages/Method'
import RealTests from './pages/RealTests'
import TestDetail from './pages/TestDetail'
import MyTests from './pages/MyTests'
import { TipProvider } from './parts/Tip'

const PAGES = [{ hash: '#/real', name: 'Real tests' }, { hash: '#/tests', name: 'My tests' }, { hash: '#/method', name: 'Can you trust it?' }]
type Theme = 'light' | 'dark'
const system = (): Theme => (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')

function useTheme() {
  const [chosen, setChosen] = useState(document.documentElement.dataset.theme as Theme | undefined)
  const [os, setOs] = useState(system)
  useEffect(() => {
    const q = matchMedia('(prefers-color-scheme: dark)')
    const follow = () => setOs(system())
    q.addEventListener('change', follow)
    return () => q.removeEventListener('change', follow)
  }, [])
  const theme = chosen ?? os
  const flip = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    document.documentElement.dataset.theme = next
    try { localStorage.setItem('theme', next) } catch { /* private window: the choice lasts until reload */ }
    setChosen(next)
  }
  return { theme, flip }
}

export default function App() {
  const { theme, flip } = useTheme()
  const [hash, setHash] = useState(location.hash)
  const me = useApi<{ name: string | null }>('/api/me')
  useEffect(() => {
    const go = () => { setHash(location.hash); window.scrollTo(0, 0) }
    window.addEventListener('hashchange', go)
    return () => window.removeEventListener('hashchange', go)
  }, [])
  const id = /^#\/tests\/(\d+)$/.exec(hash)?.[1]
  const open = PAGES.find(p => hash.startsWith(p.hash)) ?? PAGES[0]
  useEffect(() => { document.title = `${open.name} – A/B testing platform` }, [open])
  const user = me.data?.name ?? null
  const logOut = () => call('POST', '/api/logout').then(() => { me.put({ name: null }); if (id) location.hash = '#/tests' }, () => me.reload())
  return (
    <TipProvider key={hash}>
      <header className="top">
        <span className="brand">A/B testing platform</span>
        <nav aria-label="Pages">{PAGES.map(p => <a key={p.hash} href={p.hash} aria-current={p === open ? 'page' : undefined}>{p.name}</a>)}</nav>
        <div className="who">
          {user && <><span>{user}</span><button type="button" onClick={logOut}>Log out</button></>}
          <button type="button" onClick={flip}>{theme === 'dark' ? 'Light mode' : 'Dark mode'}</button>
        </div>
      </header>
      <main>
        {id ? <TestDetail key={`${id} ${user}`} id={id} /> : open.hash === '#/tests' ? <MyTests user={user} known={!!me.data} signedIn={name => me.put({ name })} />
          : open.hash === '#/method' ? <Method /> : <RealTests />}
      </main>
    </TipProvider>
  )
}
