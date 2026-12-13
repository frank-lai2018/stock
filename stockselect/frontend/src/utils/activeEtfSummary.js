// 主動式 ETF 頁（ActiveEtfView）摘要統計、路由預設與格式化純函式

export const UP_COLOR = '#EA4C4C'
export const DOWN_COLOR = '#3F9E5A'
export const BK_MAIN = 'basket4_m'
export const VALID_MAIN_TABS = ['flows', 'funds', 'research', 'verify']

export function isFiniteNum(v) {
  return v != null && v !== '' && Number.isFinite(Number(v))
}

export function upColor(v) {
  if (!isFiniteNum(v)) return '#909399'
  return Number(v) >= 0 ? UP_COLOR : DOWN_COLOR
}

export function fmtYi(v, signed = true) {
  if (!isFiniteNum(v)) return '—'
  const n = Number(v) / 1e8
  return `${signed && n > 0 ? '+' : ''}${n.toFixed(1)} 億`
}

export function fmtLots(v, signed = true) {
  if (!isFiniteNum(v)) return '—'
  const raw = Number(v) / 1000
  const lots = raw === 0 ? 0 : Math.sign(raw) * Math.round(Math.abs(raw))
  const normalized = Object.is(lots, -0) ? 0 : lots
  return `${signed && normalized > 0 ? '+' : ''}${normalized.toLocaleString('en-US')} 張`
}

export function fmtLotsAbs(v) {
  if (!isFiniteNum(v)) return '—'
  return Math.round(Number(v) / 1000).toLocaleString('en-US')
}

export function fmtPct(v, d = 1) {
  if (!isFiniteNum(v)) return '—'
  return `${(Number(v) * 100).toFixed(d)}%`
}

export function fmtSignedPct(v, d = 2) {
  if (!isFiniteNum(v)) return '—'
  const n = Number(v) * 100
  return `${n >= 0 ? '+' : ''}${n.toFixed(d)}%`
}

export function fmtKpct(k) {
  if (!isFiniteNum(k)) return '—'
  const diff = (Number(k) - 1) * 100
  return `${diff >= 0 ? '+' : ''}${diff.toFixed(2)}%`
}

export function fmtWeight(v) {
  if (!isFiniteNum(v)) return '—'
  return `${Number(v).toFixed(2)}%`
}

/**
 * 從 /api/active-etf/overview 彙總頂部 4 張摘要卡所需指標。
 */
export function summarizeOverviewKpis(ov) {
  const funds = Array.isArray(ov?.funds) ? ov.funds : []
  const asOf = ov?.as_of || null
  const updatedFunds = asOf ? funds.filter((f) => f.as_of === asOf) : funds
  const activeSlice = updatedFunds.length ? updatedFunds : funds

  let totalNav = 0
  let hasNav = false
  for (const f of funds) {
    const val = isFiniteNum(f.nav_total) ? Number(f.nav_total) : isFiniteNum(f.aum) ? Number(f.aum) : null
    if (val != null) {
      totalNav += val
      hasNav = true
    }
  }

  let buyAmt = 0
  let sellAmt = 0
  let nNew = 0
  let nAdd = 0
  let nCut = 0
  let nExit = 0
  for (const f of activeSlice) {
    if (isFiniteNum(f.buy_amt)) buyAmt += Number(f.buy_amt)
    if (isFiniteNum(f.sell_amt)) sellAmt += Number(f.sell_amt)
    nNew += Number(f.n_new || 0)
    nAdd += Number(f.n_add || 0)
    nCut += Number(f.n_cut || 0)
    nExit += Number(f.n_exit || 0)
  }

  return {
    totalCount: funds.length,
    updatedCount: updatedFunds.length,
    laggedCount: Math.max(0, funds.length - updatedFunds.length),
    totalNav: hasNav ? totalNav : null,
    buyAmt,
    sellAmt,
    netAmt: buyAmt + sellAmt,
    nNew,
    nAdd,
    nCut,
    nExit,
  }
}

/**
 * 萃取持股籃主策略（預設 basket4_m）vs 00981A 的頂部摘要與 headline。
 */
export function summarizeBasketKpi(bk, mainStrategy = BK_MAIN) {
  const rows = Array.isArray(bk?.rows) ? bk.rows : []
  const main = rows.find((r) => r.strategy === mainStrategy) || null
  const bench = rows.find((r) => r.strategy === '00981A') || null
  if (!main || !bench) return null

  const shortName = String(main.name || '').replace('持股籃 ', '')
  const beats = isFiniteNum(main.total_ret) && isFiniteNum(bench.total_ret)
    ? Number(main.total_ret) > Number(bench.total_ret)
    : false

  const headline = `${shortName}：總報酬 ${fmtSignedPct(main.total_ret, 0)}，同期 00981A ${fmtSignedPct(bench.total_ret, 0)}；`
    + `${main.months} 個月裡贏 ${main.months_beat} 個月，每月超額加總 ${fmtSignedPct(main.excess_sum, 1)}，`
    + `拿掉最好兩個月 ${fmtSignedPct(main.excess_ex_top2, 1)}`

  return { main, bench, shortName, beats, headline }
}

/**
 * 依路由 query（?etf=00981A 或 ?tab=...）與支援基金清單決定初始分頁與選取基金。
 */
export function resolveInitialRouteState(query = {}, funds = []) {
  const list = Array.isArray(funds) ? funds : []
  const want = String(query?.etf || '').trim().toUpperCase()
  if (want) {
    const matched = list.find((f) => String(f.etf_id || '').toUpperCase() === want)
    if (matched) {
      return {
        mainTab: 'funds',
        fundView: 'detail',
        selectedEtfId: matched.etf_id,
        unsupportedWanted: null,
      }
    }
    return {
      mainTab: 'funds',
      fundView: 'overview',
      selectedEtfId: list[0]?.etf_id || null,
      unsupportedWanted: want,
    }
  }

  const reqTab = String(query?.tab || '')
  const mainTab = VALID_MAIN_TABS.includes(reqTab) ? reqTab : 'flows'
  return {
    mainTab,
    fundView: 'overview',
    selectedEtfId: list[0]?.etf_id || null,
    unsupportedWanted: null,
  }
}
