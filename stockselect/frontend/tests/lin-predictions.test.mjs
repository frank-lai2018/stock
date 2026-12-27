import assert from 'node:assert/strict'
import test from 'node:test'
import { groupHit, groupName, position, slipBody, videoId } from '../src/utils/linPredictions.js'

test('parse supported YouTube links and reject malformed sources', () => {
  for (const link of ['abcdefghijk', 'https://youtu.be/abcdefghijk?t=40',
    'https://www.youtube.com/watch?v=abcdefghijk', 'https://youtube.com/live/abcdefghijk?si=abc']) {
    assert.equal(videoId(link), 'abcdefghijk')
  }
  assert.equal(videoId('https://other.invalid/watch?v=abcdefghijk'), '')
  assert.throws(() => slipBody({ source: 'abcdefghijk', stock: '2330', day: '2027-02-02', shown: '2027-02-01' }))
})

test('distinguish misses from missing, duplicate and ranked entries', () => {
  assert.equal(position({ status: 'missing' }, 'leader'), '缺榜')
  assert.equal(position({ status: 'repeat' }, 'leader'), '—')
  assert.equal(position({ status: 'genuine', positions: { leader: null } }, 'leader'), '未入榜（舊榜）')
  const row = { status: 'genuine', positions: {}, eligible: { pocket: false, leader: true } }
  assert.equal(position(row, 'pocket'), '不符合資格')
  assert.equal(position(row, 'leader'), '未進前 20')
  assert.equal(position({ status: 'late', positions: { leader: 2 } }, 'leader'), '第 2 名')
})

test('a list that never holds a group is not a miss', () => {
  const group = { total: 4, methods: {
    pocket: { hits: 0, rate: 0, covered: false },
    leader: { hits: 0, rate: 0, covered: true },
    no_chips: { hits: 1, rate: 25, covered: true } } }
  assert.equal(groupHit(group, 'pocket'), '名單不含')
  assert.equal(groupHit(group, 'leader'), '0／4（0%）')
  assert.equal(groupHit(group, 'no_chips'), '1／4（25%）')
  assert.equal(groupHit({ ...group, total: 0 }, 'no_chips'), '—')
  assert.equal(groupHit({ ...group, total: 0 }, 'pocket'), '名單不含')
  assert.equal(groupHit({ total: 4, methods: { pocket: { hits: 1, rate: 25, covered: false } } }, 'pocket'), '1／4（25%）')
  assert.equal(groupName([{ id: 'fresh', name: '從沒標過' }], 'fresh'), '從沒標過')
  assert.equal(groupName([], null), '—')
})
