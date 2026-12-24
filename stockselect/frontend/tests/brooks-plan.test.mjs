import assert from 'node:assert/strict'
import test from 'node:test'

import { COUNTS, csvText, planBasket, recordResult } from '../src/utils/brooksPlan.js'

const list = Array.from({ length: 20 }, (_, k) => ({ rank: k + 1, id: String(1000 + k), name: 'x', close: 50 + k }))

test('整籃最多用七成資金，平分給選到的檔數', () => {
  const p = planBasket(list, { money: 1000000, count: 10 })
  assert.equal(p.rows.length, 10)
  assert.equal(p.each, 70000)
  assert.equal(p.rows[0].shares, 1400)
  assert.ok(p.used <= 700000 && p.used > 690000)
  assert.equal(planBasket(list, { money: 1000000, count: 20 }).each, 35000)
})

test('沒有填資金時不顯示股數，也不會出錯', () => {
  const p = planBasket(list, { money: null, count: 20 })
  assert.equal(p.rows[0].shares, null)
  assert.equal(p.used, 0)
  assert.deepEqual(planBasket(undefined, { money: 100 }), { rows: [], each: 0, used: 0 })
  assert.equal(planBasket([{ close: 0 }], { money: 100, count: 10 }).rows[0].shares, null)
})

test('檔數選項不低於 10 檔', () => {
  assert.ok(COUNTS.every((n) => n >= 10 && n <= 20))
})

test('CSV 會跳脫引號，空值留白', () => {
  assert.equal(csvText(['a', 'b'], [['x"y', null]]), '"a","b"\r\n"x""y",""')
})

test('名單結果分成持有中與賣出', () => {
  assert.equal(recordResult({ state: '持有中', net: 3.2 }).text, '目前，扣成本')
  assert.equal(recordResult({ state: '已停利', net: 24.1 }).text, '賣出，扣成本')
  assert.equal(recordResult({ state: '等待買進', net: null }).value, null)
})
