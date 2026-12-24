import { expect, test } from 'vitest'
import { problem, type Detail } from './api'
import { pct, points, signedPct, toCsv, VERDICT, wasRight } from './format'
import { explain } from './pages/TestDetail'

test('signs and rounding', () => {
  expect(points(0.0234)).toBe('+2.3 points')
  expect(points(-0.0234)).toBe('−2.3 points')
  expect(points(-0.0001)).toBe('0.0 points')
  expect(signedPct(0.069)).toBe('+6.9%')
  expect(pct(-0.5, 0)).toBe('−50%')
})
test('a CSV keeps commas and quotes, and cannot run as a formula', () => {
  expect(toCsv([{ a: 'x,"y"', b: -1.5 }, { a: '=1+1', b: null }])).toBe('a,b\n"x,""y""",-1.5\n\'=1+1,')
})
test('errors are said in plain words', () => {
  expect(problem(409, 'That name is taken.')).toBe('That name is taken.')
  expect(problem(422, [{ loc: ['body', 'password'] }])).toMatch('8 characters')
  expect(problem(500, undefined)).toMatch('start.py')
})
test('a verdict is right only when it matches the hidden answer', () => {
  expect(wasRight('launch', 'better')).toBe(true)
  expect(wasRight('launch', 'same')).toBe(false)
  expect(wasRight('stopped', 'same')).toBe(null)
})
test('every verdict is explained, also before the first visitor', () => {
  const r = { rate_a: 0.1, rate_b: 0.12, difference: 0.02, low: 0.004, high: 0.036, p_value: 0.001, share: 1 }
  const t = { counts: { an: 5000, ax: 500, bn: 5000, bx: 600 }, result: r, min_effect: 0.02, planned: 5000, verdict: null } as unknown as Detail
  expect(explain({ ...t, verdict: 'launch' })).toContain('+0.4 to +3.6 points')
  for (const v of Object.keys(VERDICT).filter(k => k !== 'running')) expect(explain({ ...t, verdict: v as Detail['verdict'] }).length).toBeGreaterThan(40)
  expect(explain({ ...t, result: null, counts: { an: 0, ax: 0, bn: 0, bx: 0 } })).toMatch('No visitors yet')
})
