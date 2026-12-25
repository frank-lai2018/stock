import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import vm from 'node:vm'
import { compileTemplate, parse } from '@vue/compiler-sfc'

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8')
const withoutImports = (code) => code.replace(/^import .+ from .+$/gm, '').replace(/^export /gm, '')
const store = withoutImports(read('../src/stores/line.js'))
const dialog = withoutImports(parse(read('../src/components/LineSwitch.vue')).descriptor.scriptSetup.content)

/** 用假的伺服器跑開關的程式；server.on 是伺服器上的狀態，server.down 時每個請求都失敗。 */
function open(server) {
  const said = []
  const answer = async (change) => {
    if (server.down) throw new Error('offline')
    change?.()
    return { on: server.on }
  }
  const context = vm.createContext({
    ref: (value) => ({ value }), defineStore: (_, setup) => setup, defineModel: () => ({ value: true }),
    getLineSwitch: () => answer(), setLineSwitch: (on) => answer(() => { server.on = on }),
    ElMessage: { success: (text) => said.push(text), error: (text) => said.push('✗ ' + text) },
  })
  // pinia 會把 ref 拆開，這裡用 getter 代替
  vm.runInContext(`${store}\nconst made = useLineStore()\nglobalThis.line = { get on() { return made.on.value }, load: made.load, turn: made.turn }`, context)
  vm.runInContext(`{ const useLineStore = () => globalThis.line\n${dialog}\nglobalThis.page = { read, change, busy } }`, context)
  return { line: context.line, ...context.page, said }
}

test('打開對話框時讀目前的狀態，切換後以伺服器的回答為準', async () => {
  const server = { on: false }
  const p = open(server)
  assert.equal(p.line.on, null)
  await p.read()
  assert.equal(p.line.on, false)
  await p.change(true)
  assert.deepEqual([p.line.on, server.on, p.busy.value], [true, true, false])
  await p.change(false)
  assert.deepEqual([p.line.on, server.on], [false, false])
  assert.deepEqual(p.said, ['LINE 通知已打開', 'LINE 通知已關閉'])
})

test('沒有改成功時，開關留在原本的位置並說明', async () => {
  const server = { on: true }
  const p = open(server)
  await p.read()
  server.down = true
  await p.change(false)
  assert.deepEqual([p.line.on, p.busy.value], [true, false])
  assert.deepEqual(p.said, ['✗ 沒有改成功，請再試一次。'])
})

for (const path of ['../src/components/LineSwitch.vue', '../src/components/LinHoldings.vue']) {
  test(`${path} compiles`, () => {
    const { descriptor, errors } = parse(read(path))
    assert.deepEqual(errors, [])
    assert.deepEqual(compileTemplate({ source: descriptor.template.content, filename: path, id: 'line-switch' }).errors, [])
  })
}
