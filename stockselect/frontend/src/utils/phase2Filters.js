// Phase 2 改版頁面的純函式篩選與計數邏輯（便於元件共用與單元測試）

export const QUADRANT_ORDER = ['美強台強', '美強台弱', '美弱台強', '美弱台弱', '美股無對應']

export function countUsQuadrants(rows = []) {
  const counts = { all: 0 }
  for (const q of QUADRANT_ORDER) counts[q] = 0
  for (const r of rows || []) {
    if (!r?.quadrant) continue
    counts.all += 1
    if (Object.prototype.hasOwnProperty.call(counts, r.quadrant)) {
      counts[r.quadrant] += 1
    } else {
      counts[r.quadrant] = 1
    }
  }
  return counts
}

export function filterUsQuadrants(rows = [], activeQuadrant = 'all') {
  const list = rows || []
  if (!activeQuadrant || activeQuadrant === 'all') return list
  return list.filter((r) => r?.quadrant === activeQuadrant)
}

export function summarizeTradeReviewCounts(items = []) {
  let all = 0
  let win = 0
  let loss = 0
  for (const r of items || []) {
    all += 1
    if (r?.pnl != null) {
      const n = Number(r.pnl)
      if (n > 0) win += 1
      else if (n < 0) loss += 1
    }
  }
  return { all, win, loss }
}

export function filterTradeReviewItems(items = [], { outcome = 'all', keyword = '' } = {}) {
  const kw = String(keyword || '').trim().toLowerCase()
  return (items || []).filter((r) => {
    if (outcome === 'win' && !(r?.pnl != null && Number(r.pnl) > 0)) return false
    if (outcome === 'loss' && !(r?.pnl != null && Number(r.pnl) < 0)) return false
    if (kw) {
      const hay = [r?.stock_id, r?.name, r?.industry, r?.trade_type]
        .filter(Boolean)
        .join(' ')
        .toLowerCase()
      if (!hay.includes(kw)) return false
    }
    return true
  })
}

export function filterPortfolioHoldings(items = [], { alert = '', level = '' } = {}) {
  return (items || []).filter((r) => {
    if (alert && r?.alert !== alert) return false
    if (level && r?.level !== level) return false
    return true
  })
}

export function summarizeWatchlistControls({
  rsMin = 0,
  epsMin = '',
  showTarget = true,
  showTargetTrack = true,
  showHold = true,
} = {}) {
  let filterCount = 0
  if (Number(rsMin) > 0) filterCount += 1
  if (epsMin !== '' && epsMin != null && !Number.isNaN(Number(epsMin))) filterCount += 1

  let hiddenColsCount = 0
  if (!showTarget) hiddenColsCount += 1
  if (!showTargetTrack) hiddenColsCount += 1
  if (!showHold) hiddenColsCount += 1

  return {
    filterCount,
    hiddenColsCount,
    totalActive: filterCount + hiddenColsCount,
  }
}
