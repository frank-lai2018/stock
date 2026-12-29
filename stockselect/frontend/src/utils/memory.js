export const kinds = { spot: '現貨', contract: '合約', outlook: '展望' }
const DAY = 86400000
const iso = date => date.toISOString().slice(0, 10)
export function monthsBack(day, n) {
  const date = new Date(day)
  const end = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() - n + 1, 0))
  end.setUTCDate(Math.min(end.getUTCDate(), date.getUTCDate()))
  return iso(end)
}
export const daysBack = (day, n) => iso(new Date(Date.parse(day) - n * DAY))
export const pct = (a, b) => a > 0 && b > 0 ? (a / b - 1) * 100 : null
export const tone = n => n > 0 ? 'rise' : n < 0 ? 'fall' : ''
export const change = n => n == null ? '—' : (n > 0 ? '+' : '') + n.toFixed(2) + '%'
export const price = n => n == null ? '—' : n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 6 })
export const csvLine = values => values.map(v => '"' + String(v ?? '').replaceAll('"', '""') + '"').join(',')

// 永遠取基準日當天或之前的觀測。缺了一整期時不沿用更早的舊值。
export function before(points, day, tolerance = 6) {
  const p = points.findLast(([d]) => d <= day)
  return p && p[0] >= daysBack(day, tolerance) ? p : null
}
export function summary(points, today, kind) {
  const last = points.at(-1)
  if (!last) return { status: '尚無報價' }
  const [day, value] = last
  const month = before(points, monthsBack(day, 1), kind === 'contract' ? 15 : 6)
  const week = kind === 'spot' ? before(points, daysBack(day, 7)) : null
  const previous = pct(value, points.at(-2)?.[1])
  const stale = day < daysBack(today, kind === 'spot' ? 7 : 45)
  return { day, value, previous, week: pct(value, week?.[1]), month: pct(value, month?.[1]),
    base: month?.[0], stale, status: stale ? '待更新' : previous == null ? '首筆' : previous > 0 ? '上漲' : previous < 0 ? '下跌' : '持平' }
}

// 每週取最後一筆，當週取目前最新值。缺週時不把不連續的 N 筆當成 N 週。
export function weeklyAverage(points, weeks) {
  const byWeek = new Map()
  for (const p of points) {
    const d = new Date(p[0])
    const monday = daysBack(p[0], (d.getUTCDay() + 6) % 7)
    byWeek.set(monday, p)
  }
  const entries = Array.from(byWeek)
  return entries.map(([week, [day]], i) => {
    const start = i + 1 - weeks
    if (start < 0 || entries[start][0] !== daysBack(week, (weeks - 1) * 7)) return [day, null]
    return [day, entries.slice(start, i + 1).reduce((sum, [, p]) => sum + p[1], 0) / weeks]
  })
}

export function rangeStats(points) {
  if (points.length < 2) return {}
  const values = points.map(p => p[1])
  const last = values.at(-1)
  const lower = values.filter(v => v < last).length
  const ties = values.filter(v => v === last).length
  return { low: Math.min(...values), high: Math.max(...values),
    rank: Math.round(100 * (lower + (ties - 1) / 2) / (values.length - 1)) }
}

export function compareStock(history, quote) {
  const last = history.at(-1)
  if (!last) return {}
  const month = before(history, monthsBack(last[0], 1))
  const start = quote.base && before(history, quote.base)
  const end = quote.day && before(history, quote.day)
  const same = start && end && start[0] < end[0] ? pct(end[1], start[1]) : null
  const gap = same == null || quote.month == null ? null : same - quote.month
  return { latest: last[0], monthly: pct(last[1], month?.[1]), same, gap }
}

export function overlay(prices, stock) {
  const first = prices.find(([day]) => before(stock, day))
  if (!first) return null
  const base = before(stock, first[0])
  const normalize = (arr, p) => arr.filter(([d]) => d >= p[0]).map(([d, v]) => [d, v / p[1] * 100])
  return { day: first[0], stockDay: base[0], quote: normalize(prices, first), stock: normalize(stock, base), divisor: first[1] }
}

export function spark(points) {
  if (points.length < 2) return ''
  const { low, high } = rangeStats(points)
  const from = Date.parse(points[0][0])
  const duration = Date.parse(points.at(-1)[0]) - from
  return points.map(([d, v]) => [2 + (Date.parse(d) - from) / duration * 64, high === low ? 12 : 21 - 18 * (v - low) / (high - low)].join(',')).join(' ')
}
