import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { compileTemplate, parse } from '@vue/compiler-sfc'
import {
  fmtYi, fmtLots, fmtKpct, fmtSignedPct,
  summarizeOverviewKpis, summarizeBasketKpi, resolveInitialRouteState,
} from '../src/utils/activeEtfSummary.js'

test('active ETF formatters handle edge cases symmetrically', () => {
  assert.equal(fmtYi(3240000000), '+32.4 億')
  assert.equal(fmtYi(3240000000, false), '32.4 億')
  assert.equal(fmtYi(-1780000000), '-17.8 億')
  assert.equal(fmtLots(-1500), '-2 張')
  assert.equal(fmtLots(-100), '0 張')
  assert.equal(fmtKpct(1.0124), '+1.24%')
  assert.equal(fmtKpct(0.9965), '-0.35%')
  assert.equal(fmtSignedPct(0.642, 1), '+64.2%')
})

test('summarizeOverviewKpis aggregates total scale and isolates latest-date flow totals', () => {
  const ov = {
    as_of: '2026-12-11',
    funds: [
      { etf_id: '00981A', as_of: '2026-12-11', nav_total: 400e8, buy_amt: 10e8, sell_amt: -4e8, n_new: 1, n_add: 5, n_cut: 2, n_exit: 1 },
      { etf_id: '00980A', as_of: '2026-12-11', nav_total: 300e8, buy_amt: 6e8, sell_amt: -3e8, n_new: 2, n_add: 3, n_cut: 4, n_exit: 0 },
      { etf_id: '00982A', as_of: '2026-12-10', nav_total: 200e8, buy_amt: 99e8, sell_amt: -99e8, n_new: 9, n_add: 9, n_cut: 9, n_exit: 9 },
    ],
  }
  const kpi = summarizeOverviewKpis(ov)
  assert.equal(kpi.totalCount, 3)
  assert.equal(kpi.updatedCount, 2)
  assert.equal(kpi.laggedCount, 1)
  assert.equal(kpi.totalNav, 900e8)
  assert.equal(kpi.buyAmt, 16e8)
  assert.equal(kpi.sellAmt, -7e8)
  assert.equal(kpi.netAmt, 9e8)
  assert.equal(kpi.nNew, 3)
  assert.equal(kpi.nAdd, 8)
  assert.equal(kpi.nCut, 6)
  assert.equal(kpi.nExit, 1)
})

test('summarizeBasketKpi formats headline and comparison against 00981A', () => {
  const bk = {
    rows: [
      { strategy: 'basket4_m', name: '持股籃 ≥4 家（月換股）', total_ret: 0.642, months: 17, months_beat: 12, excess_sum: 0.118, excess_ex_top2: 0.064 },
      { strategy: '00981A', name: '00981A', total_ret: 0.485 },
    ],
  }
  const summary = summarizeBasketKpi(bk)
  assert.equal(summary.beats, true)
  assert.match(summary.headline, /≥4 家（月換股）/)
  assert.match(summary.headline, /\+64%/)
  assert.match(summary.headline, /17 個月裡贏 12 個月/)
  assert.equal(summarizeBasketKpi({ rows: [] }), null)
})

test('resolveInitialRouteState deep-links supported ?etf= directly into detail view', () => {
  const funds = [{ etf_id: '00981A' }, { etf_id: '00980A' }]

  assert.deepEqual(resolveInitialRouteState({ etf: '00980a' }, funds), {
    mainTab: 'funds',
    fundView: 'detail',
    selectedEtfId: '00980A',
    unsupportedWanted: null,
  })

  assert.deepEqual(resolveInitialRouteState({ etf: '00999A' }, funds), {
    mainTab: 'funds',
    fundView: 'overview',
    selectedEtfId: '00981A',
    unsupportedWanted: '00999A',
  })

  assert.deepEqual(resolveInitialRouteState({ tab: 'verify' }, funds), {
    mainTab: 'verify',
    fundView: 'overview',
    selectedEtfId: '00981A',
    unsupportedWanted: null,
  })

  assert.deepEqual(resolveInitialRouteState({}, funds), {
    mainTab: 'flows',
    fundView: 'overview',
    selectedEtfId: '00981A',
    unsupportedWanted: null,
  })
})

test('ActiveEtfView.vue parses and compiles cleanly with no template errors', () => {
  const sfc = readFileSync(new URL('../src/views/ActiveEtfView.vue', import.meta.url), 'utf8')
  const { descriptor, errors } = parse(sfc)
  assert.equal(errors.length, 0)
  const compiled = compileTemplate({
    source: descriptor.template.content,
    filename: 'ActiveEtfView.vue',
    id: 'active-etf-test',
  })
  assert.equal(compiled.errors.length, 0)
})
