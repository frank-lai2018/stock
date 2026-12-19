import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { compileTemplate, parse } from '@vue/compiler-sfc'
import { sanitizeRedirect, resolveAuthNavigation } from '../src/utils/authGuard.js'

test('sanitizeRedirect allows safe internal paths and blocks open redirects or login loops', () => {
  assert.equal(sanitizeRedirect('/portfolio'), '/portfolio')
  assert.equal(sanitizeRedirect('/review?year=2026'), '/review?year=2026')
  assert.equal(sanitizeRedirect('https://evil.example/phish'), '/portfolio')
  assert.equal(sanitizeRedirect('//evil.example/phish'), '/portfolio')
  assert.equal(sanitizeRedirect('/\\evil.example'), '/portfolio')
  assert.equal(sanitizeRedirect('/login'), '/portfolio')
  assert.equal(sanitizeRedirect('/login?redirect=/review'), '/portfolio')
  assert.equal(sanitizeRedirect(null, '/review'), '/review')
})

test('resolveAuthNavigation enforces requiresAuth and guestOnly rules accurately', () => {
  assert.deepEqual(
    resolveAuthNavigation({ path: '/portfolio', fullPath: '/portfolio', meta: { requiresAuth: true } }, false),
    { path: '/login', query: { redirect: '/portfolio' } },
  )
  assert.deepEqual(
    resolveAuthNavigation({ path: '/review', fullPath: '/review?tab=detail', meta: { requiresAuth: true } }, false),
    { path: '/login', query: { redirect: '/review?tab=detail' } },
  )
  assert.equal(
    resolveAuthNavigation({ path: '/portfolio', fullPath: '/portfolio', meta: { requiresAuth: true } }, true),
    true,
  )
  assert.equal(
    resolveAuthNavigation({ path: '/login', query: { redirect: '/review' }, meta: { guestOnly: true } }, true),
    '/review',
  )
  assert.equal(
    resolveAuthNavigation({ path: '/login', query: { redirect: 'https://evil.com' }, meta: { guestOnly: true } }, true),
    '/portfolio',
  )
  assert.equal(
    resolveAuthNavigation({ path: '/screener', fullPath: '/screener', meta: {} }, false),
    true,
  )
  // 管理員專屬路由守衛
  assert.deepEqual(
    resolveAuthNavigation({ path: '/admin/users', fullPath: '/admin/users', meta: { requiresAuth: true, requiresAdmin: true } }, false, null),
    { path: '/login', query: { redirect: '/admin/users' } },
  )
  assert.equal(
    resolveAuthNavigation({ path: '/admin/users', fullPath: '/admin/users', meta: { requiresAuth: true, requiresAdmin: true } }, true, 'user'),
    '/',
  )
  assert.equal(
    resolveAuthNavigation({ path: '/admin/users', fullPath: '/admin/users', meta: { requiresAuth: true, requiresAdmin: true } }, true, 'admin'),
    true,
  )
})

const AUTH_TOUCHED_SFC_FILES = [
  '../src/App.vue',
  '../src/views/LoginView.vue',
  '../src/views/AdminUsersView.vue',
  '../src/components/PriceChart.vue',
  '../src/views/DailyDecisionView.vue',
  '../src/components/StrategyLabPanel.vue',
]

for (const relPath of AUTH_TOUCHED_SFC_FILES) {
  test(`${relPath} parses and compiles cleanly with no template errors`, () => {
    const sfc = readFileSync(new URL(relPath, import.meta.url), 'utf8')
    const { descriptor, errors } = parse(sfc)
    assert.equal(errors.length, 0, `${relPath} parse errors: ${errors.map((e) => e.message).join('; ')}`)
    const compiled = compileTemplate({
      source: descriptor.template.content,
      filename: relPath,
      id: `auth-${relPath.replace(/[^a-z0-9]/gi, '-')}`,
    })
    assert.equal(compiled.errors.length, 0, `${relPath} template errors: ${compiled.errors.join('; ')}`)
  })
}
