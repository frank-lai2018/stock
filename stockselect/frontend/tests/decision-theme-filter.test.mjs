import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import vm from 'node:vm'
import { parse } from '@vue/compiler-sfc'
import { COMMON_THEME_CODES, hotThemeShortcuts, themeName } from '../src/utils/decisionThemes.js'

const options = [
  { code: 'memory', name: '記憶體', layer: 3, n: 33 },
  { code: 'leo_sat', name: '低軌衛星', layer: 3, n: 28 },
  { code: 'defense', name: '國防／無人機', layer: 3, n: 11 },
  { code: 'ai_software', name: 'AI 軟體／雲端／資安', layer: 3, n: 20 },
  { code: 'tpex:L000:L630', name: 'CCL path', layer: 2, n: 9 },
]
const row = (code, rank) => ({ code, heat_rank: rank, heat_score: '82.5', ret_5d: '0.1', ret_20d: '-0.1', breadth_ma20: '0.25' })
const ranked = { as_of: '2026-11-27', rows: [row('defense', 2), row('leo_sat', 1), row('ai_software', 3)] }
const source = parse(readFileSync(new URL('../src/components/DecisionThemeFilter.vue', import.meta.url), 'utf8')).descriptor.scriptSetup.content.replace(/^import .+ from .+$/gm, '')

function component(api = {}, selected = ['memory']) {
  const props = { modelValue: [...selected], asOf: '2026-11-27' }
  const emitted = [], warnings = [], calls = { options: 0, ranking: 0 }
  let mount, unmount
  const context = vm.createContext({
    ref: value => ({ value }), computed: fn => ({ get value() { return fn() } }),
    defineProps: () => props, defineEmits: () => (name, value) => { emitted.push({ name, value }); props.modelValue = value },
    onMounted: fn => { mount = fn }, onBeforeUnmount: fn => { unmount = fn },
    ElMessage: { warning: value => warnings.push(value) }, COMMON_THEME_CODES, hotThemeShortcuts, themeName,
    getThemeOptions: async () => { calls.options++; return api.options ? api.options() : options },
    getThemeRanking: async (layer, limit) => { calls.ranking++; assert.equal(layer, 3); assert.equal(limit, 8); return api.ranking ? api.ranking() : ranked },
  })
  vm.runInContext(source, context)
  return { ...vm.runInContext('({ refresh, toggle, hot, common, loading, optionsFailed, rankingFailed })', context),
    props, emitted, warnings, calls, mount: () => mount(), unmount: () => unmount() }
}

test('hot shortcuts use numerical heat rank and exclude duplicates, L2 and unknown themes without mutating inputs', () => {
  const input = { as_of: ranked.as_of, rows: [row('memory', '10'), row('leo_sat', '2'), row('leo_sat', 1), row('tpex:L000:L630', 1), row('UNKNOWN', 1), row('defense', null)] }
  const before = JSON.stringify(input)
  const result = hotThemeShortcuts(options, input, ranked.as_of)
  assert.deepEqual(result.items.map(t => t.code), ['leo_sat', 'memory'])
  assert.equal(result.items[0].name, '低軌衛星')
  assert.equal(JSON.stringify(input), before)
  assert.deepEqual(hotThemeShortcuts(options, input, ranked.as_of, 1).items.map(t => t.code), ['leo_sat'])
})

test('stale or missing rankings cannot masquerade as current hot themes', () => {
  assert.equal(hotThemeShortcuts(options, ranked, '2026-11-30').status, 'stale')
  assert.deepEqual(hotThemeShortcuts(options, ranked, '2026-11-30').items, [])
  assert.equal(hotThemeShortcuts(options, null).status, 'unavailable')
  assert.equal(hotThemeShortcuts(options, { as_of: ranked.as_of, rows: [] }).status, 'empty')
})

test('opening reads current rankings while keeping the existing theme selection and common entries', async () => {
  const c = component()
  await c.mount()
  assert.equal(c.hot.value.items[0].code, 'leo_sat')
  assert.deepEqual([...c.props.modelValue], ['memory'])
  assert.ok(c.common.value.some(t => t.code === 'tpex:L000:L630'))
  assert.equal(c.emitted.length, 0)
  assert.deepEqual(c.calls, { options: 1, ranking: 1 })
})

test('refresh rotates hot buttons without clearing a selected theme which fell out of the ranking', async () => {
  let data = ranked
  const c = component({ ranking: () => data }, ['leo_sat'])
  await c.mount()
  data = { as_of: ranked.as_of, rows: [row('ai_software', 1), row('memory', 2)] }
  await c.refresh()
  assert.equal(c.hot.value.items[0].code, 'ai_software')
  assert.deepEqual([...c.props.modelValue], ['leo_sat'])
  assert.equal(c.emitted.length, 0)
})

test('ranking request failures retain the dated last result and common filters, with a visible failure state', async () => {
  let fail = false
  const c = component({ ranking: () => { if (fail) throw new Error('offline'); return ranked } })
  await c.mount()
  fail = true
  await c.refresh()
  assert.equal(c.rankingFailed.value, true)
  assert.equal(c.hot.value.asOf, '2026-11-27')
  assert.ok(c.common.value.length)
  c.props.asOf = '2026-11-30'
  assert.equal(c.hot.value.status, 'stale')
  assert.equal(c.hot.value.items.length, 0)
  assert.equal(c.emitted.length, 0)
})

test('first-load failures leave the selected scope intact and a retry recovers', async () => {
  let fail = true
  const c = component({ options: () => { if (fail) throw new Error('offline'); return options }, ranking: () => { if (fail) throw new Error('offline'); return ranked } })
  await c.mount()
  assert.equal(c.optionsFailed.value, true)
  assert.equal(c.rankingFailed.value, true)
  assert.deepEqual([...c.props.modelValue], ['memory'])
  fail = false
  await c.refresh()
  assert.equal(c.optionsFailed.value, false)
  assert.equal(c.hot.value.status, 'ready')
  assert.equal(c.emitted.length, 0)
})

test('toggling preserves union selection, enforces the limit, and still allows removing at the limit', () => {
  const c = component()
  c.toggle('leo_sat')
  assert.deepEqual([...c.props.modelValue], ['memory', 'leo_sat'])
  c.toggle('memory')
  assert.deepEqual([...c.props.modelValue], ['leo_sat'])
  c.props.modelValue = Array.from({ length: 30 }, (_, i) => `theme${i}`)
  c.toggle('extra')
  assert.equal(c.props.modelValue.length, 30)
  assert.equal(c.warnings.length, 1)
  c.toggle('theme0')
  assert.equal(c.props.modelValue.length, 29)
})

test('repeated refresh does not launch overlapping requests and unmount discards late results', async () => {
  let resolve
  const c = component({ ranking: () => new Promise(done => { resolve = done }) })
  const pending = c.refresh()
  await c.refresh()
  assert.equal(c.calls.ranking, 1)
  c.unmount()
  resolve(ranked)
  await pending
  assert.equal(c.hot.value.items.length, 0)
  assert.equal(c.emitted.length, 0)
})
