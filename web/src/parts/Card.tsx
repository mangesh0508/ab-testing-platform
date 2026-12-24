import { useId, useState, type ReactNode } from 'react'
import { toCsv, type Row } from '../format'

export interface Column { key: string; label: string; show?: (v: never) => string }

interface Props {
  title: string; subtitle: string; className?: string; stale?: boolean
  file: string; rows: Row[]; columns: Column[]; children: ReactNode; close?: () => void
}

/** A chart with its table view and CSV download. The table and the file hold the same rows the chart draws.
 *  Pass no columns when the content is a table already. */
export function Card({ title, subtitle, className = '', stale, file, rows, columns, children, close }: Props) {
  const [table, setTable] = useState(false)
  const id = useId()
  const download = () => {
    const url = URL.createObjectURL(new Blob([toCsv(rows)], { type: 'text/csv' }))
    const a = Object.assign(document.createElement('a'), { href: url, download: `${file}.csv` })
    a.click()
    URL.revokeObjectURL(url)
  }
  return (
    <section className={`card ${className}`} aria-labelledby={id}>
      <header className="card-head">
        <div><h2 id={id}>{title}</h2><p>{subtitle}</p></div>
        <div className="card-tools">
          {columns.length > 0 && <button type="button" aria-pressed={table} onClick={() => setTable(!table)}>{table ? 'Chart' : 'Table'}</button>}
          <button type="button" onClick={download} disabled={!rows.length} aria-label={`Download ${title} as CSV`}>CSV</button>
          {close && <button type="button" onClick={close}>Close</button>}
        </div>
      </header>
      <div className={`card-body ${stale ? 'stale' : ''}`} aria-busy={stale}>
        {table ? (
          <div className="table-scroll" tabIndex={0} role="region" aria-label={`${title}, table`}>
            <table>
              <thead><tr>{columns.map(c => <th key={c.key} scope="col" className={typeof rows[0]?.[c.key] === 'number' ? 'num' : ''}>{c.label}</th>)}</tr></thead>
              <tbody>{rows.map((r, i) => (
                <tr key={i}>{columns.map(c => (
                  <td key={c.key} className={typeof r[c.key] === 'number' ? 'num' : ''}>
                    {r[c.key] === null ? '–' : c.show ? c.show(r[c.key] as never) : r[c.key]}
                  </td>))}
                </tr>))}
              </tbody>
            </table>
          </div>
        ) : children}
      </div>
    </section>
  )
}
