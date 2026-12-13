import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { compileTemplate, parse } from '@vue/compiler-sfc'
import {
  fmtWan, formatAccountBrief, summarizeMarketPill, buildActiveFilterChips,
} from '../src/utils/dailyDecisionSummary.js'

test('formatAccountBrief summarizes personal and model account modes concisely', () => {
  assert.equal(fmtWan(1000000), '100 萬')
  assert.equal(fmtWan(1255000), '125.5 萬')
  assert.match(
    formatAccountBrief({ account_kind: 'personal', capital: 1500000, available_capital: 800000, risk_per_trade_pct: 0.75, lot_size: 1000 }),
    /淨值 150 萬・可用 80 萬・單筆風險 0\.75%・整張優先/,
  )
  assert.match(
    formatAccountBrief({ account_kind: 'model', capital: 1000000, available_capital: 1000000, risk_per_trade_pct: 0.75, lot_size: 1 }),
    /模型基準/,
  )
})

test('summarizeMarketPill classifies above, below, stale, and classic mode correctly', () => {
  assert.equal(summarizeMarketPill({ above: true, ma_days: 60 }, false), null)

  const up = summarizeMarketPill({ above: true, ma_days: 60, close: 23418, ma: 22680, gap_pct: 3.25, date: '2026-12-11' }, true)
  assert.equal(up.tone, 'success')
  assert.match(up.text, /站上 60 日線 \(\+3\.3%\)/)

  const down = summarizeMarketPill({ above: false, ma_days: 60, close: 21800, ma: 22500, gap_pct: -3.11, date: '2026-12-11' }, true)
  assert.equal(down.tone, 'danger')
  assert.match(down.text, /跌破 60 日線 \(-3\.1%\)/)

  const stale = summarizeMarketPill(null, true)
  assert.equal(stale.tone, 'warning')
})

test('buildActiveFilterChips tracks removable chips and accurate drawer badge counts', () => {
  const form = {
    mode: 'trend_hold',
    theme_codes: ['ai_server', 'leo_sat'],
    combine: ['holder_concentration'],
    ranking: 'growth_quality',
    min_amt: 50000000,
    eps_min: 0,
    revenue_yoy_min: 10,
    gross_margin_chg_min: null,
    recent: 10,
  }
  const res = buildActiveFilterChips(form, {
    themeNameByCode: { ai_server: 'AI 伺服器', leo_sat: '低軌衛星' },
    combineLabelByCode: { holder_concentration: '籌碼集中：近 4 期千張增' },
    rankingLabels: { rs: 'RS 排序', growth_quality: '營收品質 → RS' },
  })
  assert.equal(res.themeCount, 2)
  assert.equal(res.comboFundCount, 6)
  assert.deepEqual(res.chips.map((c) => c.label), [
    '族群：AI 伺服器',
    '族群：低軌衛星',
    '加強：籌碼集中',
    '排序：營收品質 → RS',
    '均額 5 千萬+',
    '單季 EPS ≥ 0',
    '營收 YoY ≥ 10%',
    '突破觀察：近 2 週',
  ])

  // classic mode ignores combine and non-RS ranking
  const classicRes = buildActiveFilterChips({ ...form, mode: 'classic' })
  assert.equal(classicRes.chips.some((c) => c.kind === 'combine' || c.kind === 'ranking'), false)
})

test('DailyDecisionView.vue parses and compiles cleanly with no template errors', () => {
  const sfc = readFileSync(new URL('../src/views/DailyDecisionView.vue', import.meta.url), 'utf8')
  const { descriptor, errors } = parse(sfc)
  assert.equal(errors.length, 0)
  const compiled = compileTemplate({
    source: descriptor.template.content,
    filename: 'DailyDecisionView.vue',
    id: 'daily-decision-test',
  })
  assert.equal(compiled.errors.length, 0)
})
