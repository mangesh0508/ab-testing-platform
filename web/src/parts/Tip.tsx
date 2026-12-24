import { createContext, useCallback, useContext, useState, type FocusEvent, type PointerEvent, type ReactNode } from 'react'

export interface TipLine { label: string; value: string; colour?: string }
interface TipState { x: number; y: number; title: string; lines: TipLine[] }

export function TipBody({ title, lines }: { title: string; lines: TipLine[] }) {
  return (
    <div className="tip">
      <div className="tip-title">{title}</div>
      {lines.map(l => (
        <div className="tip-line" key={l.label}>
          <span className="tip-key" style={{ background: l.colour ?? 'transparent' }} />
          <strong>{l.value}</strong><span>{l.label}</span>
        </div>
      ))}
    </div>
  )
}

const TipContext = createContext<(t: TipState | null) => void>(() => {})

export function TipProvider({ children }: { children: ReactNode }) {
  const [tip, setTip] = useState<TipState | null>(null)
  const right = tip ? tip.x > window.innerWidth / 2 : false
  return (
    <TipContext.Provider value={setTip}>
      {children}
      {tip && (
        <div className="tip-float" role="presentation"
          style={{ top: tip.y + 14, ...(right ? { right: window.innerWidth - tip.x + 12 } : { left: tip.x + 12 }) }}>
          <TipBody title={tip.title} lines={tip.lines} />
        </div>
      )}
    </TipContext.Provider>
  )
}

/** Spread on any mark: the same details on hover, on keyboard focus, and read out as its label. */
export function useTip() {
  const show = useContext(TipContext)
  return useCallback((title: string, lines: TipLine[]) => ({
    tabIndex: 0,
    role: 'img',
    'aria-label': `${title}: ${lines.map(l => `${l.label} ${l.value}`).join(', ')}`,
    onPointerMove: (e: PointerEvent) => show({ x: e.clientX, y: e.clientY, title, lines }),
    onPointerLeave: () => show(null),
    onFocus: (e: FocusEvent) => {
      if (!e.currentTarget.matches(':focus-visible')) return
      const b = e.currentTarget.getBoundingClientRect()
      show({ x: b.left + b.width / 2, y: b.bottom - 8, title, lines })
    },
    onBlur: () => show(null),
  }), [show])
}
