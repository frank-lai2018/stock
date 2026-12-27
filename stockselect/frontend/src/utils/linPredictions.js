export function videoId(input) {
  const text = input.trim()
  const idPattern = /^[A-Za-z0-9_-]{11}$/
  if (idPattern.test(text)) return text
  try {
    const url = new URL(text)
    const host = url.hostname.replace(/^(www|m)\./, '')
    let id
    if (host === 'youtu.be') id = url.pathname.slice(1)
    if (host === 'youtube.com') {
      id = url.pathname === '/watch' ? url.searchParams.get('v') :
        url.pathname.match(/^\/(?:live|shorts|embed)\/([^/]+)/)?.[1]
    }
    return idPattern.test(id || '') ? id : ''
  } catch {
    return ''
  }
}

export function position(row, key) {
  if (row.status === 'repeat') return '—'
  if (row.status === 'missing') return '缺榜'
  if (row.positions[key]) return '第 ' + row.positions[key] + ' 名'
  if (row.eligible?.[key] === false) return '不符合資格'
  return row.eligible?.[key] ? '未進前 20' : '未入榜（舊榜）'
}

/** 一群股票在某份名單的命中。熟股、新股名單本來就只收其中一群，不能當成漏選。 */
export function groupHit(group, key) {
  const m = group.methods[key]
  if (!m.covered && !m.hits) return '名單不含'
  return group.total ? `${m.hits}／${group.total}（${m.rate}%）` : '—'
}

export function groupName(groups, id) {
  return groups.find(g => g.id === id)?.name || '—'
}

export function slipBody(form) {
  const video = videoId(form.source)
  if (!video) throw new Error('請填入 YouTube 直播網址或 11 碼影片 ID')
  if (!/^[1-9]\d{3}$/.test(form.stock)) throw new Error('請填入四位數股票代號')
  if (!form.day || !form.shown || form.shown < form.day) throw new Error('請確認買進日與首次公開日')
  return { stock: form.stock, day: form.day, act: form.act, shown: form.shown, second: form.second, video }
}
