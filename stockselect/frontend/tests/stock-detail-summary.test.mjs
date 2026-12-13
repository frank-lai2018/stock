import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { compileTemplate, parse } from '@vue/compiler-sfc'
import {
  UP_COLOR, DOWN_COLOR,
  fmtRatioPct, fmtPct, fmtLotsFromShares, perLevelOf,
  buildSignalBadges, buildKpiItems, summarizeRecentSignals,
} from '../src/utils/stockDetailSummary.js'

test('formatters handle positive, negative, zero, and null safely', () => {
  assert.equal(fmtRatioPct(0.184, 1, true), '+18.4%')
  assert.equal(fmtRatioPct(-0.052, 1, true), '-5.2%')
  assert.equal(fmtRatioPct(null, 1, true), '—')
  assert.equal(fmtPct(34.8, 1, true), '+34.8%')
  assert.equal(fmtPct(null, 2), '—')
  assert.equal(fmtLotsFromShares(24680000, true), '+24,680 張')
  assert.equal(fmtLotsFromShares(-1500, true), '-2 張')
  assert.equal(fmtLotsFromShares(-100, true), '0 張')
  assert.equal(fmtLotsFromShares(null), '—')
})

test('perLevelOf maps historical PER percentiles consistently', () => {
  assert.equal(perLevelOf(85).text, '偏貴')
  assert.equal(perLevelOf(65).text, '略偏貴')
  assert.equal(perLevelOf(50).text, '合理')
  assert.equal(perLevelOf(25).text, '略偏便宜')
  assert.equal(perLevelOf(10).text, '便宜')
  assert.equal(perLevelOf(null), null)
})

test('buildSignalBadges produces structured clickable badges for bullish stock with active ETF', () => {
  const stock = {
    rs_rating: 92,
    trend_template: true,
    vcp: true,
    ma_bull: true,
    above_ma60: true,
    eps_accel: true,
    eps_yoy_accel: true,
    mf_accumulate: true,
    vpa_accum_20d: 4,
    vpa_distrib_20d: 1,
    per_pctile: 68,
    per_med3y: 19.2,
  }
  const aetf = { n_issuers: 4, n_etfs: 5, in_basket: true, holders: [{ etf_id: '00981A' }] }
  const badges = buildSignalBadges(stock, aetf)
  const byKey = Object.fromEntries(badges.map((b) => [b.key, b]))

  assert.equal(byKey.rs.label, 'RS 92')
  assert.equal(byKey.rs.effect, 'dark')
  assert.equal(byKey.trend_template.label, '趨勢範本 ✓')
  assert.equal(byKey.vcp.label, 'VCP 收縮')
  assert.equal(byKey.ma_bull.label, '均線多頭')
  assert.equal(byKey.above_ma60, undefined)
  assert.equal(byKey.eps_accel.label, '盈餘雙加速')
  assert.equal(byKey.eps_accel.targetTab, 'fundamental')
  assert.equal(byKey.mf_accumulate.label, '主力承接')
  assert.equal(byKey.mf_accumulate.targetSubTab, 'signals')
  assert.equal(byKey.per_pctile.label, 'PER位階 68%・略偏貴')
  assert.equal(byKey.per_pctile.targetTab, 'valuation')
  assert.equal(byKey.active_etf.label, '主動ETF 4家★')
  assert.equal(byKey.active_etf.targetTab, 'chips')
  assert.equal(byKey.active_etf.targetSubTab, 'active_etf')
})

test('buildSignalBadges handles bearish / distribution stock without active ETF', () => {
  const stock = {
    rs_rating: 32,
    trend_template: false,
    vcp: false,
    ma_bull: false,
    above_ma60: false,
    ma60: 120.5,
    mf_distribute: true,
    vpa_accum_20d: 0,
    vpa_distrib_20d: 3,
    per_pctile: 15,
  }
  const badges = buildSignalBadges(stock, { holders: [] })
  const byKey = Object.fromEntries(badges.map((b) => [b.key, b]))

  assert.equal(byKey.rs.type, 'info')
  assert.equal(byKey.above_ma60.label, '季線下')
  assert.equal(byKey.mf_distribute.label, '主力出貨警示')
  assert.equal(byKey.per_pctile.label, 'PER位階 15%・便宜')
  assert.equal(byKey.active_etf, undefined)
})

test('buildKpiItems preserves stock metrics and adapts cleanly for ETFs', () => {
  const stock = {
    security_type: 'stock',
    ret_3m: 0.15,
    ret_12_1: -0.04,
    above_ma60: true,
    roe: 21.5,
    eps: 3.45,
    per: 18.2,
    dividend_yield: 3.1,
    rev_yoy: 12.4,
    inst_net_20d: 5000000,
    foreign_ratio: 42.1,
    big1000_pct: 61.3,
    big1000_up_weeks: 4,
    big1000_down_weeks: 0,
  }
  const stockItems = buildKpiItems(stock)
  const sMap = Object.fromEntries(stockItems.map((i) => [i.key, i]))
  assert.equal(sMap.ret_3m.value, '+15.0%')
  assert.equal(sMap.ret_3m.color, UP_COLOR)
  assert.equal(sMap.ret_12_1.color, DOWN_COLOR)
  assert.equal(sMap.inst_net_20d.value, '+5,000 張')
  assert.equal(sMap.big1000_pct.sub, '連增4週')
  assert.equal(sMap.big1000_pct.subColor, UP_COLOR)

  const etfStock = {
    security_type: 'etf',
    ret_3m: 0.08,
    ret_12_1: 0.12,
    above_ma60: true,
    dividend_yield: 4.5,
    inst_net_20d: -2000000,
    foreign_ratio: 1.2,
    big1000_pct: 38.0,
    big1000_up_weeks: 0,
    big1000_down_weeks: 3,
  }
  const etfInfo = {
    latest: { nav: 14.82, close: 14.9, premium_discount: 0.54, aum: 14280000000, units: 963560000, trade_date: '2026-12-11' },
  }
  const etfItems = buildKpiItems(etfStock, etfInfo)
  const eMap = Object.fromEntries(etfItems.map((i) => [i.key, i]))
  assert.equal(eMap.etf_nav.value, 14.82)
  assert.equal(eMap.etf_pd.value, '+0.54%')
  assert.equal(eMap.etf_aum.value, '142.8 億')
  assert.equal(eMap.rev_yoy, undefined)
  assert.equal(eMap.big1000_pct.sub, '連減3週')
  assert.equal(eMap.big1000_pct.subColor, DOWN_COLOR)
})

test('summarizeRecentSignals merges VPA and K-bar signals newest-first and counts categories', () => {
  const vpa = [
    { date: '2026-12-10', name: '承接量', dir: 'bull', phase: '承接' },
    { date: '2026-12-01', name: '量價背離', dir: 'bear', phase: '出貨' },
  ]
  const pats = [
    { date: '2026-12-11', name: '紅三兵', dir: 'bull' },
    { date: '2026-12-05', name: '十字線', dir: 'neutral' },
  ]
  const res = summarizeRecentSignals(vpa, pats, 3)
  assert.equal(res.total, 4)
  assert.equal(res.vpaByPhase['承接'], 1)
  assert.equal(res.vpaByPhase['出貨'], 1)
  assert.equal(res.patByDir.bull, 1)
  assert.equal(res.patByDir.neutral, 1)
  assert.deepEqual(res.recent.map((r) => `${r.date}:${r.kind}`), [
    '2026-12-11:K棒',
    '2026-12-10:VPA',
    '2026-12-05:K棒',
  ])
})

test('StockDetailView.vue parses and compiles cleanly with no template errors', () => {
  const sfc = readFileSync(new URL('../src/views/StockDetailView.vue', import.meta.url), 'utf8')
  const { descriptor, errors } = parse(sfc)
  assert.equal(errors.length, 0)
  const compiled = compileTemplate({
    source: descriptor.template.content,
    filename: 'StockDetailView.vue',
    id: 'stock-detail-test',
  })
  assert.equal(compiled.errors.length, 0)
})
