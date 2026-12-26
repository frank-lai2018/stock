import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { compileTemplate, parse } from '@vue/compiler-sfc'
import {
  buildNewWatchlistCsv,
  fmtHigh60Gap,
  fmtPlainPct,
  fmtPrice,
  fmtRank,
  fmtSignedPct,
  fmtTurnoverM,
  fmtVolRatio,
  selectNewMethod,
  visibleNewRows,
} from '../src/utils/linNewWatchlist.js'

const sampleWatchlist = {
  as_of: '2026-12-24',
  ready_count: 735,
  unseen_count: 568,
  default_method: 'leader',
  methods: [
    {
      id: 'leader',
      name: '強於市場與同業',
      features: ['20日均額', '20日月強度', '5日週強度', '5日同業超額'],
      rows: Array.from({ length: 15 }, (_, i) => ({
        rank: i + 1,
        stock: String(2300 + i),
        name: `測試股"${i + 1}`,
        sector: '通信網路業',
        close: 125.5,
        score_pct: 96.4,
        amt20_m: 245.2,
        amt_rank: 91.4,
        r20_pct: 28.3,
        r20_rank: 96.2,
        r5_pct: 12.1,
        r5_rank: 96.1,
        peer5_pct: 9.8,
        peer5_rank: 97.2,
        to_high60_pct: -1.4,
        high60_rank: 86.6,
        close_pos_pct: 95.0,
        close_pos_rank: 95.9,
        vol_ratio: 1.85,
        vol_rank: 82.9,
      })),
    },
    {
      id: 'pressure',
      name: '接近前高且收盤強',
      features: ['20日均額', '接近60日前高', '當日收盤位置', '當日量比'],
      rows: [{ rank: 1, stock: '3036', name: '文曄', sector: '電子通路業', close: 118, score_pct: 93.5 }],
    },
  ],
}

test('selectNewMethod and visibleNewRows handle selection, fallback, and top-N slicing', () => {
  assert.equal(selectNewMethod(sampleWatchlist, 'pressure').id, 'pressure')
  assert.equal(selectNewMethod(sampleWatchlist, 'unknown').id, 'leader')
  assert.equal(selectNewMethod(null, 'leader'), null)

  const leader = selectNewMethod(sampleWatchlist, 'leader')
  assert.equal(visibleNewRows(leader, 10).length, 10)
  assert.equal(visibleNewRows(leader, 20).length, 15)
  assert.deepEqual(visibleNewRows(null, 10), [])
})

test('linNewWatchlist formatters handle positive, negative, and missing values cleanly', () => {
  assert.equal(fmtPrice(1234.567), '1,234.57')
  assert.equal(fmtPrice(null), '—')
  assert.equal(fmtRank(96.24), '96.2')
  assert.equal(fmtRank(null), '—')
  assert.equal(fmtSignedPct(12.34), '+12.3%')
  assert.equal(fmtSignedPct(-3.21), '-3.2%')
  assert.equal(fmtSignedPct(null), '—')
  assert.equal(fmtPlainPct(88.5), '88.5%')
  assert.equal(fmtPlainPct(null), '—')
  assert.equal(fmtVolRatio(2.345), '2.35x')
  assert.equal(fmtVolRatio(null), '—')
  assert.equal(fmtTurnoverM(245.2), '2.5 億')
  assert.equal(fmtTurnoverM(35.6), '3,560 萬')
  assert.equal(fmtTurnoverM(null), '—')
  assert.equal(fmtHigh60Gap(2.94), '突破 +2.9%')
  assert.equal(fmtHigh60Gap(0), '突破 +0.0%')
  assert.equal(fmtHigh60Gap(-1.42), '-1.4%')
  assert.equal(fmtHigh60Gap(null), '—')
})

test('buildNewWatchlistCsv quotes fields and preserves headers and rows', () => {
  const leader = selectNewMethod(sampleWatchlist, 'leader')
  const csv = buildNewWatchlistCsv('2026-12-24', leader, visibleNewRows(leader, 2))
  const lines = csv.split('\r\n')
  assert.equal(lines.length, 3)
  assert.match(lines[0], /^"訊號日","觀察視角","新股順位","代號","名稱"/)
  assert.match(lines[1], /^"2026-12-24","強於市場與同業","1","2300","測試股""1"/)
})

test('LinNewWatchlist.vue and LinScreenerView.vue parse and compile cleanly', () => {
  for (const relPath of ['../src/components/LinNewWatchlist.vue', '../src/views/LinScreenerView.vue']) {
    const sfc = readFileSync(new URL(relPath, import.meta.url), 'utf8')
    const { descriptor, errors } = parse(sfc)
    assert.equal(errors.length, 0, `${relPath} parse errors: ${errors.map((e) => e.message).join('; ')}`)
    const compiled = compileTemplate({
      source: descriptor.template.content,
      filename: relPath,
      id: `new-watch-${relPath.replace(/[^a-z0-9]/gi, '-')}`,
    })
    assert.equal(compiled.errors.length, 0, `${relPath} template errors: ${compiled.errors.join('; ')}`)
  }
})
