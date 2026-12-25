import assert from 'node:assert/strict'
import test from 'node:test'
import { count, day, price, signed, verdict } from '../src/utils/linHoldings.js'

const now = '2026-12-29'

test('每一筆的結論', () => {
  assert.deepEqual(verdict({ state: 'sell', since: '2026-12-28', why: '收 85，比買價 100 低 15.0%' }, now), {
    label: '12/28 起該賣', type: 'danger', why: '收 85，比買價 100 低 15.0%',
  })
  assert.deepEqual(verdict({ state: 'hold', room_pct: -3.24, sell_close: 1234.5 }, now), {
    label: '續抱', type: 'success', why: '收盤再跌 3.2%，到 1,234.5 就該賣',
  })
  assert.equal(verdict({ state: 'waiting' }, now).label, '還沒檢查')
  assert.equal(verdict({ state: 'unknown' }, now).label, '無法檢查')
})

test('同一檔有一筆該賣就算該賣', () => {
  const rows = [{ stock: '1', state: 'sell' }, { stock: '1', state: 'hold' }, { stock: '2', state: 'hold' }, { stock: '2', state: 'hold' }, { stock: '3', state: 'unknown' }]
  assert.deepEqual(count(rows), { sell: 1, hold: 1, all: 3 })
  assert.deepEqual(count([]), { sell: 0, hold: 0, all: 0 })
})

test('日期、價格與漲跌的寫法', () => {
  assert.equal(day('2026-05-19', now), '05/19')
  assert.equal(day('2025-05-19', now), '2025/05/19')
  assert.equal(day(null, now), '')
  assert.equal(price(1234.567), '1,234.57')
  assert.equal(price(null), '—')
  assert.equal(signed(5), '+5.0%')
  assert.equal(signed(-12.34), '-12.3%')
  assert.equal(signed(null), '—')
})
