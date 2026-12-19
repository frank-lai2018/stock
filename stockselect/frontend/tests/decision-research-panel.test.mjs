import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import vm from 'node:vm'
import { parse } from '@vue/compiler-sfc'

const source = parse(readFileSync(new URL('../src/components/DecisionResearchPanel.vue', import.meta.url), 'utf8')).descriptor.scriptSetup.content
const script = source.replace(/^import .+ from .+$/gm, '')

function panel(api = {}) {
  const calls = { read: 0, status: 0, run: 0 }
  const requests = []
  const timers = new Map()
  let mount, unmount, timerId = 0
  const context = vm.createContext({
    defineProps: () => ({ lotSize: 1 }),
    ref: value => ({ value }), computed: fn => ({ get value() { return fn() } }), nextTick: async () => {},
    onMounted: fn => { mount = fn }, onBeforeUnmount: fn => { unmount = fn },
    echarts: {}, ElMessage: { error() {} },
    setTimeout: fn => { timers.set(++timerId, fn); return timerId }, clearTimeout: id => timers.delete(id),
    getDecisionResearch: async () => { calls.read++; return api.read?.() ?? { status: 'outdated', variants: [] } },
    getDecisionResearchStatus: async () => { calls.status++; return api.status?.() ?? { status: 'idle', job_id: null } },
    runDecisionResearch: async params => { calls.run++; requests.push(params); return api.run?.(params) ?? { status: 'running', job_id: 'new' } },
  })
  vm.runInContext(script, context)
  return {
    ...vm.runInContext('({ rerun, load, reload, refreshStatus, job, result, busy, jobError, startDate, endDate, dateRangeError, dateEdited })', context), calls, timers, requests,
    mount: () => mount(), unmount: () => unmount(),
    async tick() { const [id, fn] = timers.entries().next().value; timers.delete(id); await fn() },
  }
}

test('opening the research tab only reads existing report and status', async () => {
  const p = panel()
  await p.mount()
  assert.deepEqual(p.calls, { read: 1, status: 1, run: 0 })
  assert.equal(p.timers.size, 0)
})

test('double clicks start once, poll progress and automatically load the completed report', async () => {
  let finishStart
  let status = { status: 'running', job_id: 'new', stage: 'scan', completed: 2, total: 4 }
  let report = { status: 'outdated', variants: [] }
  const p = panel({ run: () => new Promise(resolve => { finishStart = resolve }), status: () => status, read: () => report })
  const first = p.rerun()
  assert.equal(p.busy.value, true)
  await p.rerun()
  assert.equal(p.calls.run, 1)
  finishStart({ status: 'running', job_id: 'new' })
  await first
  await p.tick()
  assert.equal(p.job.value.completed, 2)
  status = { status: 'completed', job_id: 'new' }
  report = { status: 'in_sample', variants: [{ name: 'new report' }] }
  await p.tick()
  assert.equal(p.result.value.variants[0].name, 'new report')
  assert.equal(p.busy.value, false)
  assert.equal(p.calls.run, 1)
  assert.equal(p.timers.size, 0)
})

test('POST timeout checks status without resubmitting work', async () => {
  const p = panel({ run: () => { throw new Error('timeout') }, status: () => ({ status: 'running', job_id: 'accepted' }) })
  await p.rerun()
  assert.equal(p.calls.run, 1)
  assert.equal(p.calls.status, 1)
  assert.equal(p.job.value.job_id, 'accepted')
  assert.equal(p.jobError.value, '')
  assert.equal(p.timers.size, 1)
})

test('reload reconnects to ongoing research, a read failure retries and leaving stops polling', async () => {
  let fail = false
  const p = panel({ status: () => { if (fail) throw new Error('offline'); return { status: 'running', job_id: 'existing' } } })
  await p.mount()
  assert.equal(p.busy.value, true)
  fail = true
  await p.tick()
  assert.equal(p.timers.size, 1)
  assert.ok(p.jobError.value)
  p.unmount()
  assert.equal(p.timers.size, 0)
  assert.equal(p.calls.run, 0)
})

test('an older report request cannot overwrite the newly completed report', async () => {
  let oldResponse
  let i = 0
  const p = panel({ read: () => ++i === 1 ? new Promise(resolve => { oldResponse = resolve }) : { status: 'in_sample', fingerprint: 'new' } })
  const old = p.load()
  await p.load()
  oldResponse({ status: 'outdated', fingerprint: 'old' })
  await old
  assert.equal(p.result.value.fingerprint, 'new')
})

test('a command-line research lock prevents a second launch from the panel', async () => {
  const p = panel({ status: () => ({ status: 'idle', external_running: true }) })
  await p.mount()
  await p.rerun()
  assert.equal(p.calls.run, 0)
})

test('chosen dates are submitted as a fixed snapshot and empty end remains automatic', async () => {
  const p = panel()
  p.startDate.value = '2025-01-01'
  p.endDate.value = '2025-06-30'
  await p.rerun()
  assert.equal(p.requests[0].start_date, '2025-01-01')
  assert.equal(p.requests[0].end_date, '2025-06-30')
  p.startDate.value = '2025-03-01'
  assert.equal(p.requests[0].start_date, '2025-01-01')
  const automatic = panel()
  await automatic.rerun()
  assert.equal(automatic.requests[0].end_date, null)
})

test('invalid, reversed and future dates cannot start a background job', async () => {
  for (const [start, end] of [[null,null],['2025-02-30',null],['2025-06-30','2025-01-01'],['2999-01-01',null],['2025-01-01','2999-01-01']]) {
    const p = panel()
    p.startDate.value = start
    p.endDate.value = end
    assert.ok(p.dateRangeError.value)
    await p.rerun()
    assert.equal(p.calls.run, 0)
  }
})

test('saved dates are restored on reopening, without replacing newly edited dates on reload', async () => {
  const p = panel({ read: () => ({ status:'in_sample',research_request:{start_date:'2025-01-01',end_date:'2025-06-30'} }) })
  await p.mount()
  assert.equal(p.startDate.value,'2025-01-01')
  assert.equal(p.endDate.value,'2025-06-30')
  p.startDate.value = '2025-03-01'
  p.dateEdited()
  await p.reload()
  assert.equal(p.startDate.value,'2025-03-01')
  assert.equal(p.calls.run,0)
})
