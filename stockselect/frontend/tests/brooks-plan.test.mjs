import assert from 'node:assert/strict'
import test from 'node:test'

import { COUNTS, csvText, number, planBasket, recordResult, shortAction, shortState, shortTrades, signed, tone } from '../src/utils/brooksPlan.js'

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

test('數字、漲跌與顏色的寫法', () => {
  assert.equal(number(1234.5), '1,234.5')
  assert.equal(number(null), '—')
  assert.equal(signed(8), '+8.0%')
  assert.equal(signed(-2.34), '−2.3%')
  assert.equal(signed(33, 0, ''), '+33')
  assert.equal(signed(null), '—')
  assert.deepEqual([1, -1, 0, null].map(tone), ['up', 'down', '', ''])
})

test('每日短線：只有前 5 檔、沒抱著、大盤允許時才寫開盤買', () => {
  assert.equal(shortAction({ buy: true, held: false }, true), '開盤買')
  assert.equal(shortAction({ buy: true, held: false }, false), '只對照，不買')
  assert.equal(shortAction({ buy: true, held: true }, true), '紀錄裡還抱著，不重複買')
  assert.equal(shortAction({ buy: false, held: false }, true), '候補，不買')
})

test('每日短線：還抱著與已賣出分開，沒買到的不算還抱著', () => {
  const rows = ['等待買進', '沒買到', '持有中', '明天開盤賣出', '已停利', '到期賣出'].map((state, k) => ({ state, day: k }))
  assert.deepEqual(shortTrades(rows, 'open').map((r) => r.state), ['等待買進', '持有中', '明天開盤賣出'])
  assert.deepEqual(shortTrades(rows, 'closed').map((r) => r.state), ['沒買到', '已停利', '到期賣出'])
  assert.equal(shortTrades(rows, 'all').length, 6)
  assert.deepEqual(shortTrades(undefined, 'open'), [])
  assert.equal(shortState({ state: '等待買進', day: 0 }), '明天開盤買進')
  assert.equal(shortState({ state: '持有中', day: 3 }), '持有中，第 3 日')
  assert.equal(shortState({ state: '沒買到', day: 0 }), '沒買到')
})
