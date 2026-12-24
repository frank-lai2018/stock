// Brooks 月選：依總資金算出整籃每檔可以買幾股

export const BASKET_SHARE = 0.7   // 一籃最多用七成資金
export const COUNTS = [10, 15, 20]   // 少於 10 檔時，最差一籃會賠八成以上

export function planBasket(list, { money = 0, count = 20, share = BASKET_SHARE } = {}) {
  const picked = (list || []).slice(0, count)
  const total = Number(money) > 0 ? Number(money) : 0
  const each = picked.length ? (total * share) / picked.length : 0
  const rows = picked.map((r) => {
    const shares = total && r.close > 0 ? Math.floor(each / r.close) : null
    return { ...r, shares, cost: shares == null ? null : shares * r.close }
  })
  return { rows, each, used: rows.reduce((sum, r) => sum + (r.cost || 0), 0) }
}

export function csvText(headers, rows) {
  const quote = (v) => '"' + String(v ?? '').replaceAll('"', '""') + '"'
  return [headers, ...rows].map((r) => r.map(quote).join(',')).join('\r\n')
}

// 已存名單的顯示文字：持有中顯示目前平均，賣出後顯示扣成本的結果
export function recordResult(r) {
  if (!r || r.net == null) return { text: '—', value: null }
  const sold = r.state !== '持有中' && r.state !== '明天開盤全部賣出'
  return { text: sold ? '賣出，扣成本' : '目前，扣成本', value: r.net }
}
