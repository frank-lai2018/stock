import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { compileTemplate, parse } from '@vue/compiler-sfc'
import {
  buildFamiliarCsv,
  defaultWarmupScope,
  familiarSourceBadge,
  filterForwardRows,
  filterWarmupRows,
  warmupStageTag,
} from '../src/utils/linScreenerExtras.js'

test('warmup filters and stage tags map E2, Q, and stages accurately', () => {
  const warmup = {
    rows: [
      { stock: '2383', in_e2: true, in_q: true, stage: 'above' },
      { stock: '3017', in_e2: true, in_q: false, stage: 'above_black' },
      { stock: '6590', in_e2: false, in_q: true, stage: 'near' },
    ],
  }
  assert.equal(defaultWarmupScope('E2'), 'E2')
  assert.equal(defaultWarmupScope('Q'), 'Q')
  assert.equal(defaultWarmupScope('E1'), 'all')
  assert.deepEqual(filterWarmupRows(warmup, 'E2').map((r) => r.stock), ['2383', '3017'])
  assert.deepEqual(filterWarmupRows(warmup, 'Q').map((r) => r.stock), ['2383', '6590'])
  assert.equal(filterWarmupRows(warmup, 'all').length, 3)

  assert.equal(warmupStageTag('above').type, 'danger')
  assert.equal(warmupStageTag('above_black').type, 'warning')
  assert.equal(warmupStageTag('near').type, 'info')
})

test('familiarSourceBadge and buildFamiliarCsv format titles, slips, and conditions cleanly', () => {
  assert.equal(familiarSourceBadge({ named20: 14, ever_titled: true, has_slip: true }), '近20場標 14 次 · 曾秀扣訊單')
  assert.equal(familiarSourceBadge({ named20: 0, ever_titled: true, last_titled: '2026-10-15', has_slip: false }), '更早標過（10-15）')
  assert.equal(familiarSourceBadge({ named20: 0, ever_titled: false, has_slip: true }), '曾秀扣訊單')

  const csv = buildFamiliarCsv('2026-12-24', { name: '近 20 場常標口袋股' }, [
    {
      rank: 1,
      stock: '3443',
      name: '創意',
      sector: '半導體業',
      close: 1420,
      named20: 14,
      last_titled: '2026-12-24',
      has_slip: true,
      cond_count: 3,
      cond_labels: ['營收成長', '外資連買3日', '營收創24月高'],
      amt20_m: 15900,
      bias20_pct: 2.1,
      r20_pct: 20.4,
      r5_pct: 4.5,
      yoy3: 32.1,
    },
  ])
  const lines = csv.split('\r\n')
  assert.equal(lines.length, 2)
  assert.match(lines[1], /"2026-12-24","近 20 場常標口袋股","1","3443","創意"/)
  assert.match(lines[1], /"營收成長、外資連買3日、營收創24月高"/)
})

test('filterForwardRows filters by engine, genuine/buy sample, and status', () => {
  const rows = [
    { stock: '1', engine: 'E2', genuine: true, action: 'buy', status: 'open' },
    { stock: '2', engine: 'E2', genuine: false, action: 'skip', status: 'closed' },
    { stock: '3', engine: 'E1', genuine: true, action: 'buy', status: 'closed' },
  ]
  assert.equal(filterForwardRows(rows).length, 3)
  assert.deepEqual(filterForwardRows(rows, { engine: 'E2' }).map((r) => r.stock), ['1', '2'])
  assert.deepEqual(filterForwardRows(rows, { sample: 'genuine' }).map((r) => r.stock), ['1', '3'])
  assert.deepEqual(filterForwardRows(rows, { sample: 'buy', status: 'closed' }).map((r) => r.stock), ['3'])
})

test('All Lin screener SFC components parse and compile cleanly with zero errors', () => {
  const files = [
    '../src/components/LinWeeklyWarmup.vue',
    '../src/components/LinFamiliarWatchlist.vue',
    '../src/components/LinNewWatchlist.vue',
    '../src/components/LinForwardBoard.vue',
    '../src/views/LinScreenerView.vue',
  ]
  for (const relPath of files) {
    const sfc = readFileSync(new URL(relPath, import.meta.url), 'utf8')
    const { descriptor, errors } = parse(sfc)
    assert.equal(errors.length, 0, `${relPath} parse errors: ${errors.map((e) => e.message).join('; ')}`)
    const compiled = compileTemplate({
      source: descriptor.template.content,
      filename: relPath,
      id: `extras-${relPath.replace(/[^a-z0-9]/gi, '-')}`,
    })
    assert.equal(compiled.errors.length, 0, `${relPath} template errors: ${compiled.errors.join('; ')}`)
  }
})
