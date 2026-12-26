import assert from 'node:assert/strict'
import test from 'node:test'
import { position, slipBody, videoId } from '../src/utils/linPredictions.js'

test('parse supported YouTube links and reject malformed sources', () => {
  for (const link of ['abcdefghijk', 'https://youtu.be/abcdefghijk?t=40',
    'https://www.youtube.com/watch?v=abcdefghijk', 'https://youtube.com/live/abcdefghijk?si=abc']) {
    assert.equal(videoId(link), 'abcdefghijk')
  }
  assert.equal(videoId('https://other.invalid/watch?v=abcdefghijk'), '')
  assert.throws(() => slipBody({ source: 'abcdefghijk', stock: '2330', day: '2027-02-02', shown: '2027-02-01' }))
})

test('distinguish misses from missing, duplicate and ranked entries', () => {
  assert.equal(position({ status: 'missing' }, 'leader'), '—')
  assert.equal(position({ status: 'repeat' }, 'leader'), '—')
  assert.equal(position({ status: 'genuine', positions: { leader: null } }, 'leader'), '漏選')
  assert.equal(position({ status: 'late', positions: { leader: 2 } }, 'leader'), '第 2 名')
})
