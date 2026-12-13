// 首頁（HomeView）與資料健康狀態條用的純函式摘要／格式化工具

export const UP_COLOR = '#EA4C4C'
export const DOWN_COLOR = '#3F9E5A'

export function isFiniteNum(v) {
  return v != null && v !== '' && Number.isFinite(Number(v))
}

export function trendColor(v) {
  if (!isFiniteNum(v) || Number(v) === 0) return ''
  return Number(v) > 0 ? UP_COLOR : DOWN_COLOR
}

export function fmtYi(v, digits = 0) {
  if (!isFiniteNum(v)) return '—'
  return `${(Number(v) / 1e8).toFixed(digits)} 億`
}

export function fmtYiSigned(v, digits = 1) {
  if (!isFiniteNum(v)) return '—'
  const n = Number(v) / 1e8
  return `${n > 0 ? '+' : ''}${n.toFixed(digits)} 億`
}

export function fmtYiRawSigned(v, digits = 2) {
  if (!isFiniteNum(v)) return '—'
  const n = Number(v)
  return `${n > 0 ? '+' : ''}${n.toFixed(digits)}`
}

export function fmtPctSigned(v, digits = 2) {
  if (!isFiniteNum(v)) return '—'
  const n = Number(v)
  return `${n >= 0 ? '+' : ''}${n.toFixed(digits)}%`
}

export function fmtRatioPctSigned(v, digits = 1) {
  if (!isFiniteNum(v)) return '—'
  const n = Number(v) * 100
  return `${n >= 0 ? '+' : ''}${n.toFixed(digits)}%`
}

export function fmtWanLot(v, digits = 1) {
  if (!isFiniteNum(v)) return '—'
  return `${(Number(v) / 1e4).toFixed(digits)} 萬張`
}

export function fmtWanLotSigned(v, digits = 1) {
  if (!isFiniteNum(v)) return '—'
  const n = Number(v) / 1e4
  return `${n >= 0 ? '+' : ''}${n.toFixed(digits)} 萬張`
}

export function fmtLots(v) {
  if (!isFiniteNum(v)) return '—'
  return Number(v).toLocaleString('en-US')
}

export function fmtLotsSigned(v) {
  if (!isFiniteNum(v)) return '—'
  const n = Number(v)
  return `${n >= 0 ? '+' : ''}${n.toLocaleString('en-US')}`
}

/**
 * 計算漲跌家數紅／灰／綠視覺比例條百分比。
 */
export function calcBreadthBar(breadth) {
  const up = isFiniteNum(breadth?.up) ? Math.max(0, Number(breadth.up)) : 0
  const flat = isFiniteNum(breadth?.flat) ? Math.max(0, Number(breadth.flat)) : 0
  const down = isFiniteNum(breadth?.down) ? Math.max(0, Number(breadth.down)) : 0
  const total = up + flat + down
  if (!total) {
    return { total: 0, upPct: 0, flatPct: 0, downPct: 0 }
  }
  const upPct = Math.round((up / total) * 1000) / 10
  const downPct = Math.round((down / total) * 1000) / 10
  const flatPct = Math.max(0, Math.round((100 - upPct - downPct) * 10) / 10)
  return { total, upPct, flatPct, downPct }
}

/**
 * 計算近 N 日指數走勢的區間高低與期間漲跌摘要。
 */
export function summarizeIndexRange(rows) {
  if (!Array.isArray(rows) || !rows.length) return null
  const closes = rows.map((r) => Number(r.close)).filter(Number.isFinite)
  if (!closes.length) return null
  const first = closes[0]
  const last = closes[closes.length - 1]
  const high = Math.max(...closes)
  const low = Math.min(...closes)
  const periodPct = first > 0 ? ((last / first) - 1) * 100 : null
  return { high, low, first, last, periodPct, count: closes.length }
}

/**
 * 決定資料健康狀態條的精簡標題、異常項目數與是否應自動展開明細。
 */
export function summarizeHealthStatus(result, error = '') {
  if (error) {
    return {
      tone: 'error',
      title: '資料健康狀態讀取失敗',
      issueLabels: [],
      autoExpand: true,
    }
  }
  if (!result) {
    return {
      tone: 'loading',
      title: '正在檢查資料與夜間更新狀態…',
      issueLabels: [],
      autoExpand: false,
    }
  }
  const issues = (result.data || []).filter((d) => d.status !== 'ok')
  if (result.ok) {
    return {
      tone: 'ok',
      title: '每日必要資料已更新',
      issueLabels: [],
      autoExpand: false,
    }
  }
  const issueLabels = issues.map((d) => d.label).filter(Boolean)
  const suffix = issueLabels.length ? `（${issueLabels.join('、')}）` : ''
  return {
    tone: 'warning',
    title: `有資料需要確認${suffix}`,
    issueLabels,
    autoExpand: true,
  }
}
