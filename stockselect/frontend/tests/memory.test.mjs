import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { compileTemplate, parse } from '@vue/compiler-sfc'
import { before, change, compareStock, csvLine, monthsBack, overlay, rangeStats, summary, weeklyAverage } from '../src/utils/memory.js'

const points = [['2026-11-30',23.11], ['2026-12-07',22.87]]
test('calendar month clamps to month end and a missing baseline stays blank', () => {
  assert.equal(monthsBack('2024-03-31',1),'2024-02-29')
  const s = summary(points,'2026-12-29','spot')
  assert.equal(change(s.week),'-1.04%')
  assert.equal(s.stale,true)
  assert.equal(s.month,null)
  assert.equal(summary(points,'2026-12-29','contract').week,null)
  assert.equal(summary([], '2026-12-29','spot').status,'尚無報價')
  assert.equal(summary(points.slice(0,1),'2026-12-01','spot').previous,null)
})
test('weekly average respects gaps and the last quote in each week', () => {
  const p = [['2026-12-01',2],['2026-12-04',3],['2026-12-07',5],['2026-12-21',12]]
  assert.deepEqual(weeklyAverage(p,2),[['2026-12-04',null],['2026-12-07',4],['2026-12-21',null]])
  assert.equal(before(p,'2026-12-20'),null)
})
test('rebasing uses only a known prior close and rejects missing history', () => {
  const stock = [['2026-11-27',100],['2026-12-01',120]]
  const result = overlay(points,stock)
  assert.equal(result.stockDay,'2026-11-27')
  assert.equal(result.quote[0][1],100)
  assert.equal(result.stock[1][1],120)
  assert.equal(overlay(points,[['2026-12-08',44]]),null)
})
test('stock and quote changes use matching periods and preserve zero returns', () => {
  const s = summary([['2026-11-30',10],['2026-12-31',10]],'2026-12-31','spot')
  const cmp = compareStock([['2026-11-30',50],['2026-12-31',60]],s)
  assert.equal(change(cmp.gap),'+20.00%')
  assert.equal(compareStock([],s).same,undefined)
  assert.equal(change(null),'—')
  assert.equal(change(s.month),'0.00%')
})
test('tied percentiles and quoted CSV text', () => {
  assert.equal(rangeStats(points).rank,0)
  assert.equal(rangeStats([['a',8], ['b',8]]).rank,50)
  assert.equal(csvLine(['a,b','"data"',null]),'"a,b","""data""",""')
})
for (const relPath of ['../src/views/MemoryView.vue', '../src/components/MemoryImport.vue', '../src/components/MemoryChart.vue']) {
  test(`${relPath} parses and compiles cleanly with no template errors`, () => {
    const sfc = readFileSync(new URL(relPath, import.meta.url), 'utf8')
    const { descriptor, errors } = parse(sfc)
    assert.equal(errors.length, 0)
    const compiled = compileTemplate({ source: descriptor.template.content, filename: relPath, id: relPath })
    assert.equal(compiled.errors.length, 0)
  })
}
