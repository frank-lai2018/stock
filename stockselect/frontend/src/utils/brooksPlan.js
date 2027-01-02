// Brooks 月選：依總資金算出整籃每檔可以買幾股，以及「每日短線」的顯示文字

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

export const number = (v, digits = 2, fixed = false) => v == null ? '—'
  : Number(v).toLocaleString('zh-TW', { maximumFractionDigits: digits, minimumFractionDigits: fixed ? digits : 0 })
export const signed = (v, digits = 1, unit = '%') => v == null ? '—'
  : (v > 0 ? '+' : v < 0 ? '−' : '') + number(Math.abs(v), digits, true) + unit
export const tone = (v) => v == null || v === 0 ? '' : v > 0 ? 'up' : 'down'

// 每日短線：名單上這一檔明天要不要買
export function shortAction(row, allowed) {
  if (!row.buy) return '候補，不買'
  if (row.held) return '紀錄裡還抱著，不重複買'
  return allowed ? '開盤買' : '只對照，不買'
}

const HOLDING = ['等待買進', '持有中', '明天開盤賣出']
export function shortTrades(trades, which) {
  return (trades || []).filter((r) => which === 'all' || HOLDING.includes(r.state) === (which === 'open'))
}

export function shortState(r) {
  if (r.state === '等待買進') return '明天開盤買進'
  return r.day ? `${r.state}，第 ${r.day} 日` : r.state
}
