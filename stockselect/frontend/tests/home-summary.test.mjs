import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { compileTemplate, parse } from '@vue/compiler-sfc'
import {
  UP_COLOR, DOWN_COLOR, trendColor,
  fmtYi, fmtYiSigned, fmtPctSigned, fmtRatioPctSigned, fmtWanLot, fmtWanLotSigned,
  calcBreadthBar, summarizeIndexRange, summarizeHealthStatus,
} from '../src/utils/homeSummary.js'

test('home formatters handle positive, negative, and null values cleanly', () => {
  assert.equal(fmtYi(432800000000), '4328 億')
  assert.equal(fmtYi(null), '—')
  assert.equal(fmtYiSigned(480000000), '+4.8 億')
  assert.equal(fmtYiSigned(-240000000), '-2.4 億')
  assert.equal(fmtPctSigned(0.8), '+0.80%')
  assert.equal(fmtPctSigned(-1.25), '-1.25%')
  assert.equal(fmtRatioPctSigned(0.182), '+18.2%')
  assert.equal(fmtWanLot(8124000), '812.4 萬張')
  assert.equal(fmtWanLotSigned(68000), '+6.8 萬張')
  assert.equal(fmtWanLotSigned(-32000), '-3.2 萬張')
  assert.equal(trendColor(1), UP_COLOR)
  assert.equal(trendColor(-1), DOWN_COLOR)
  assert.equal(trendColor(0), '')
})

test('calcBreadthBar computes proportions safely and handles missing values', () => {
  const bar = calcBreadthBar({ up: 1128, flat: 142, down: 516 })
  assert.equal(bar.total, 1786)
  assert.equal(bar.upPct, 63.2)
  assert.equal(bar.downPct, 28.9)
  assert.equal(bar.flatPct, 7.9)
  assert.equal(Math.round((bar.upPct + bar.flatPct + bar.downPct) * 10) / 10, 100)

  assert.deepEqual(calcBreadthBar(null), { total: 0, upPct: 0, flatPct: 0, downPct: 0 })
  assert.deepEqual(calcBreadthBar({ up: 0, flat: 0, down: 0 }), { total: 0, upPct: 0, flatPct: 0, downPct: 0 })
})

test('summarizeIndexRange computes high, low, and period return accurately', () => {
  const res = summarizeIndexRange([
    { trade_date: '2026-06-01', close: 20000 },
    { trade_date: '2026-09-01', close: 23500 },
    { trade_date: '2026-12-11', close: 22000 },
  ])
  assert.equal(res.low, 20000)
  assert.equal(res.high, 23500)
  assert.equal(Math.round(res.periodPct * 100) / 100, 10)
  assert.equal(summarizeIndexRange([]), null)
})

test('summarizeHealthStatus stays collapsed when healthy and auto-expands on warning or error', () => {
  const ok = summarizeHealthStatus({ ok: true, data: [{ label: '日行情', status: 'ok' }] }, '')
  assert.equal(ok.tone, 'ok')
  assert.equal(ok.autoExpand, false)

  const warn = summarizeHealthStatus({
    ok: false,
    data: [
      { label: '日行情', status: 'ok' },
      { label: '融資融券', status: 'needs_check' },
    ],
  }, '')
  assert.equal(warn.tone, 'warning')
  assert.equal(warn.autoExpand, true)
  assert.deepEqual(warn.issueLabels, ['融資融券'])
  assert.match(warn.title, /融資融券/)

  const err = summarizeHealthStatus(null, '連線失敗')
  assert.equal(err.tone, 'error')
  assert.equal(err.autoExpand, true)
})

test('HomeView.vue and DataHealthPanel.vue parse and compile cleanly', () => {
  for (const rel of ['../src/views/HomeView.vue', '../src/components/DataHealthPanel.vue']) {
    const sfc = readFileSync(new URL(rel, import.meta.url), 'utf8')
    const { descriptor, errors } = parse(sfc)
    assert.equal(errors.length, 0, `${rel} parse errors`)
    const compiled = compileTemplate({
      source: descriptor.template.content,
      filename: rel,
      id: rel.replace(/[^a-z0-9]/gi, '-'),
    })
    assert.equal(compiled.errors.length, 0, `${rel} template compile errors`)
  }
})
