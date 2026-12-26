import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { compileTemplate, parse } from '@vue/compiler-sfc'
import {
  filterItemsByThemes,
  loadThemeOptionsCached,
  shortThemeName,
  summarizeResultThemes,
} from '../src/utils/resultThemes.js'

const HERE = dirname(fileURLToPath(import.meta.url))

test('shortThemeName formats L3 market themes and L2 chain nodes concisely', () => {
  assert.equal(shortThemeName({ code: 'cpo', name: 'CPO／矽光子／光通訊' }), 'CPO')
  assert.equal(shortThemeName({ code: 'memory', name: '記憶體（DRAM／NAND／HBM）' }), '記憶體')
  assert.equal(shortThemeName({ code: 'leo_sat', name: '低軌衛星' }), '低軌衛星')
  assert.equal(shortThemeName({ code: 'networking', name: '網通設備／Wi-Fi 7／交換器' }), '網通設備')
  assert.equal(shortThemeName({ code: 'cybersecurity', name: '資安／網安設備' }), '資安')
  assert.equal(shortThemeName({ code: 'biotech', name: '生技製藥／新藥／CDMO' }), '生技製藥')
  assert.equal(shortThemeName({ code: 'fintech_pos', name: '數位支付／POS／電商金流' }), '數位支付')
  assert.equal(shortThemeName({ code: 'tpex:L000:L630', name: '電子零組件 > 銅箔基板' }), 'CCL')
  assert.equal(shortThemeName({ code: 'tpex:D000:D120', name: '半導體 > 光通訊IC（範例）' }), '光通訊IC')
})

test('filterItemsByThemes performs multi-select OR union and preserves all when empty', () => {
  const items = [
    { stock_id: '3081', theme_codes: ['cpo'] },
    { stock_id: '2408', theme_codes: ['memory'] },
    { stock_id: '3491', theme_codes: ['leo_sat', 'cpo'] },
    { stock_id: '2881', theme_codes: [] },
  ]
  assert.equal(filterItemsByThemes(items, []).length, 4)
  assert.deepEqual(
    filterItemsByThemes(items, ['cpo']).map((r) => r.stock_id),
    ['3081', '3491'],
  )
  assert.deepEqual(
    filterItemsByThemes(items, ['memory', 'leo_sat']).map((r) => r.stock_id),
    ['2408', '3491'],
  )
})

test('summarizeResultThemes ranks hit themes first and keeps selected zero-hit themes visible', () => {
  const items = [
    { stock_id: '3081', theme_codes: ['cpo'] },
    { stock_id: '3450', theme_codes: ['cpo'] },
    { stock_id: '2408', theme_codes: ['memory'] },
  ]
  const options = [
    { code: 'cpo', name: 'CPO／矽光子／光通訊', layer: 3, n: 28 },
    { code: 'memory', name: '記憶體（DRAM／NAND／HBM）', layer: 3, n: 32 },
    { code: 'leo_sat', name: '低軌衛星', layer: 3, n: 19 },
    { code: 'tpex:D000:D120', name: '半導體 > 光通訊IC', layer: 2, n: 8 },
  ]
  const summary = summarizeResultThemes(items, options, ['leo_sat'], 6)
  assert.equal(summary.counts.cpo, 2)
  assert.equal(summary.counts.memory, 1)
  assert.equal(summary.counts.leo_sat || 0, 0)
  // Selected theme ('leo_sat') comes first, followed by highest hit counts ('cpo', 'memory')
  assert.equal(summary.chips[0].code, 'leo_sat')
  assert.equal(summary.chips[0].selected, true)
  assert.equal(summary.chips[1].code, 'cpo')
  assert.equal(summary.chips[1].count, 2)
  assert.equal(summary.chips[2].code, 'memory')
  assert.equal(summary.groups.length, 2)
})

test('loadThemeOptionsCached deduplicates concurrent calls and caches array results', async () => {
  let calls = 0
  const fetcher = async () => {
    calls++
    return [{ code: 'cpo', name: 'CPO', layer: 3, n: 28 }]
  }
  const [a, b] = await Promise.all([loadThemeOptionsCached(fetcher), loadThemeOptionsCached(fetcher)])
  assert.equal(calls, 1)
  assert.deepEqual(a, b)
})

for (const rel of [
  '../src/components/ResultThemeFilter.vue',
  '../src/components/ResultTable.vue',
  '../src/components/PatternScanner.vue',
  '../src/components/PatternResultTable.vue',
  '../src/components/BreakoutDecisionTable.vue',
  '../src/components/PriceActionTable.vue',
  '../src/views/ScreenerView.vue',
  '../src/views/GrowthView.vue',
  '../src/views/PatternScreenerView.vue',
  '../src/views/BreakoutDecisionView.vue',
  '../src/views/PriceActionDecisionView.vue',
  '../src/views/WeeklyBreakoutView.vue',
  '../src/views/BacktestView.vue',
]) {
  test(`${rel} parses and compiles cleanly with no template errors`, () => {
    const src = readFileSync(resolve(HERE, rel), 'utf8')
    const { descriptor, errors } = parse(src, { filename: rel })
    assert.deepEqual(errors, [])
    if (descriptor.template) {
      const compiled = compileTemplate({ source: descriptor.template.content, filename: rel, id: rel })
      assert.deepEqual(compiled.errors, [])
    }
  })
}
