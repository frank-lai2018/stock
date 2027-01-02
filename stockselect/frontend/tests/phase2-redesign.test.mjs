import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { compileTemplate, parse } from '@vue/compiler-sfc'
import { FILTER_GROUPS, summarizeScreenerFilters } from '../src/utils/screenerFilters.js'
import { DIRECT_NAV_LINKS, buildNavGroups, countGroupItems, findActiveGroupKey } from '../src/utils/navConfig.js'
import {
  QUADRANT_ORDER,
  countUsQuadrants,
  filterUsQuadrants,
  summarizeTradeReviewCounts,
  filterTradeReviewItems,
  filterPortfolioHoldings,
  summarizeWatchlistControls,
} from '../src/utils/phase2Filters.js'

test('summarizeScreenerFilters counts all five groups and handles in_universe correctly', () => {
  assert.equal(FILTER_GROUPS.length, 5)

  // 預設狀態（in_universe: true）不計入任何條件
  const empty = summarizeScreenerFilters({ in_universe: true, security_type: '', rs_rating_min: null })
  assert.equal(empty.totalActive, 0)
  assert.deepEqual(empty.counts, { momentum: 0, growth: 0, valuation: 0, chips: 0, renko: 0 })

  const active = summarizeScreenerFilters(
    {
      security_type: 'stock',
      theme: 'ai_server',
      rs_rating_min: 75,
      vcp: true,
      eps_accel: true,
      per_max: 25,
      aetf_held_min: 3,
      in_universe: false,
      renko_bull: true,
      renko_tlb_agree: true,
    },
    { themeNameByCode: { ai_server: 'AI 伺服器' } },
  )

  assert.deepEqual(active.counts, { momentum: 4, growth: 1, valuation: 1, chips: 2, renko: 2 })
  assert.equal(active.totalActive, 10)
  assert.ok(active.chips.some((c) => c.key === 'theme' && c.label === '族群：AI 伺服器'))
  assert.ok(active.chips.some((c) => c.key === 'in_universe' && c.label === '含非母體股票'))
  assert.ok(active.chips.some((c) => c.key === 'aetf_held_min' && c.label === '主動ETF持有 ≥3家'))
})

test('countUsQuadrants and filterUsQuadrants classify and filter all quadrants accurately', () => {
  const rows = [
    { code: 'a', quadrant: '美強台強' },
    { code: 'b', quadrant: '美強台強' },
    { code: 'c', quadrant: '美強台弱' },
    { code: 'd', quadrant: '美弱台強' },
    { code: 'e', quadrant: '美股無對應' },
  ]
  const counts = countUsQuadrants(rows)
  assert.equal(QUADRANT_ORDER.length, 5)
  assert.equal(counts.all, 5)
  assert.equal(counts['美強台強'], 2)
  assert.equal(counts['美強台弱'], 1)
  assert.equal(counts['美弱台強'], 1)
  assert.equal(counts['美弱台弱'], 0)
  assert.equal(counts['美股無對應'], 1)

  assert.equal(filterUsQuadrants(rows, 'all').length, 5)
  assert.deepEqual(filterUsQuadrants(rows, '美強台強').map((r) => r.code), ['a', 'b'])
  assert.deepEqual(filterUsQuadrants(rows, '美弱台弱'), [])
})

test('summarizeTradeReviewCounts and filterTradeReviewItems handle win/loss/keyword filters', () => {
  const items = [
    { stock_id: '2330', name: '台積電', industry: '半導體業', trade_type: '現股', pnl: 50000 },
    { stock_id: '2383', name: '台光電', industry: '電子零組件', trade_type: '融資', pnl: -12000 },
    { stock_id: '3017', name: '奇鋐', industry: '電腦週邊', trade_type: '現股', pnl: 0 },
  ]

  assert.deepEqual(summarizeTradeReviewCounts(items), { all: 3, win: 1, loss: 1 })
  assert.equal(filterTradeReviewItems(items, { outcome: 'all', keyword: '' }).length, 3)
  assert.deepEqual(filterTradeReviewItems(items, { outcome: 'win' }).map((r) => r.stock_id), ['2330'])
  assert.deepEqual(filterTradeReviewItems(items, { outcome: 'loss' }).map((r) => r.stock_id), ['2383'])
  assert.deepEqual(filterTradeReviewItems(items, { outcome: 'all', keyword: '半導體' }).map((r) => r.stock_id), ['2330'])
  assert.deepEqual(filterTradeReviewItems(items, { outcome: 'loss', keyword: '融資' }).map((r) => r.stock_id), ['2383'])
  assert.deepEqual(filterTradeReviewItems(items, { outcome: 'win', keyword: '2383' }), [])
})

test('filterPortfolioHoldings filters by alert and diagnostic level independently or together', () => {
  const holdings = [
    { stock_id: '2330', alert: 'trim', level: 'strong' },
    { stock_id: '2383', alert: 'stop', level: 'reduce' },
    { stock_id: '3017', alert: null, level: 'strong' },
    { stock_id: '6669', alert: 'trim', level: 'watch' },
  ]
  assert.equal(filterPortfolioHoldings(holdings, {}).length, 4)
  assert.deepEqual(filterPortfolioHoldings(holdings, { alert: 'trim' }).map((r) => r.stock_id), ['2330', '6669'])
  assert.deepEqual(filterPortfolioHoldings(holdings, { level: 'strong' }).map((r) => r.stock_id), ['2330', '3017'])
  assert.deepEqual(filterPortfolioHoldings(holdings, { alert: 'trim', level: 'strong' }).map((r) => r.stock_id), ['2330'])
})

test('summarizeWatchlistControls counts active filters and hidden column toggles', () => {
  assert.deepEqual(
    summarizeWatchlistControls({ rsMin: 0, epsMin: '', showTarget: true, showTargetTrack: true, showHold: true }),
    { filterCount: 0, hiddenColsCount: 0, totalActive: 0 },
  )
  assert.deepEqual(
    summarizeWatchlistControls({ rsMin: 70, epsMin: '0', showTarget: false, showTargetTrack: true, showHold: false }),
    { filterCount: 2, hiddenColsCount: 2, totalActive: 4 },
  )
})

test('navConfig builds accurate group counts, descriptions, and active group matching', () => {
  assert.equal(DIRECT_NAV_LINKS.length, 2)
  const groupsNoLin = buildNavGroups({ hasLinStreams: false })
  assert.deepEqual(groupsNoLin.map((g) => countGroupItems(g)), [4, 14, 4])

  const groupsWithLin = buildNavGroups({ hasLinStreams: true })
  assert.deepEqual(groupsWithLin.map((g) => countGroupItems(g)), [5, 14, 4])
  assert.equal(findActiveGroupKey(groupsWithLin, '/memory'), 'market')
  assert.equal(findActiveGroupKey(groupsWithLin, '/themes'), 'market')
  assert.equal(findActiveGroupKey(groupsWithLin, '/screener'), 'screen')
  assert.equal(findActiveGroupKey(groupsWithLin, '/lin-screener'), 'screen')
  assert.equal(findActiveGroupKey(groupsWithLin, '/lin-overview'), 'screen')
  assert.equal(findActiveGroupKey(groupsWithLin, '/brooks'), 'screen')
  assert.equal(findActiveGroupKey(groupsWithLin, '/portfolio'), 'trade')
  assert.equal(findActiveGroupKey(groupsWithLin, '/'), null)

  // 確認所有子項目都具備說明文字
  for (const g of groupsWithLin) {
    for (const sec of g.sections) {
      for (const item of sec.items) {
        assert.ok(item.label && item.desc && item.path.startsWith('/'))
      }
    }
  }
})

const PHASE2_SFC_FILES = [
  '../src/App.vue',
  '../src/components/FilterPanel.vue',
  '../src/views/ScreenerView.vue',
  '../src/views/LinScreenerView.vue',
  '../src/views/ThemeView.vue',
  '../src/views/UsThemeView.vue',
  '../src/views/TradeReviewView.vue',
  '../src/views/PortfolioView.vue',
  '../src/views/WatchlistView.vue',
]

for (const relPath of PHASE2_SFC_FILES) {
  test(`${relPath} parses and compiles cleanly with no template errors`, () => {
    const sfc = readFileSync(new URL(relPath, import.meta.url), 'utf8')
    const { descriptor, errors } = parse(sfc)
    assert.equal(errors.length, 0, `${relPath} parse errors: ${errors.map((e) => e.message).join('; ')}`)
    const compiled = compileTemplate({
      source: descriptor.template.content,
      filename: relPath,
      id: `phase2-${relPath.replace(/[^a-z0-9]/gi, '-')}`,
    })
    assert.equal(compiled.errors.length, 0, `${relPath} template errors: ${compiled.errors.join('; ')}`)
  })
}
