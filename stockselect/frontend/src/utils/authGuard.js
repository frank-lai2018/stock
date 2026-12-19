// 前端路由權限判斷純函式（供 router.beforeEach 與單元測試共用）

/**
 * 過濾登入後的重導目標，僅允許站內相對路徑，避免開放重導漏洞與 /login 迴圈。
 */
export function sanitizeRedirect(target, fallback = '/portfolio') {
  if (typeof target !== 'string') return fallback
  const trimmed = target.trim()
  if (!trimmed.startsWith('/') || trimmed.startsWith('//') || trimmed.startsWith('/\\')) {
    return fallback
  }
  if (trimmed === '/login' || trimmed.startsWith('/login?')) {
    return fallback
  }
  return trimmed
}

/**
 * 決定 vue-router beforeEach 的導向結果。
 */
export function resolveAuthNavigation(to, authenticated, role = null) {
  const isAuthed = Boolean(authenticated)
  if ((to?.meta?.requiresAuth || to?.meta?.requiresAdmin) && !isAuthed) {
    return {
      path: '/login',
      query: { redirect: sanitizeRedirect(to.fullPath || to.path, '/portfolio') },
    }
  }
  if (to?.meta?.requiresAdmin && role !== 'admin') {
    return '/'
  }
  if (to?.meta?.guestOnly && isAuthed) {
    return sanitizeRedirect(to.query?.redirect, '/portfolio')
  }
  return true
}
