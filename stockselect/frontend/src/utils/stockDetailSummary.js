// 個股頁頂部摘要、關鍵訊號徽章與近期價量/K棒彙整純函式

export const UP_COLOR = '#EA4C4C'
export const DOWN_COLOR = '#3F9E5A'
export const MUTED_COLOR = '#909399'

export function isFiniteNum(v) {
  return v != null && v !== '' && Number.isFinite(Number(v))
}

export function fmtRatioPct(v, digits = 1, signed = false) {
  if (!isFiniteNum(v)) return '—'
  const n = Number(v) * 100
  const prefix = signed && n > 0 ? '+' : ''
  return `${prefix}${n.toFixed(digits)}%`
}

export function fmtPct(v, digits = 2, signed = false) {
  if (!isFiniteNum(v)) return '—'
  const n = Number(v)
  const prefix = signed && n > 0 ? '+' : ''
  return `${prefix}${n.toFixed(digits)}%`
}

export function fmtNum(v, digits = 0, signed = false) {
  if (!isFiniteNum(v)) return '—'
  const n = Number(v)
  const prefix = signed && n > 0 ? '+' : ''
  return `${prefix}${n.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })}`
}

export function sharesToLots(shares) {
  if (!isFiniteNum(shares)) return null
  const raw = Number(shares) / 1000
  const lots = raw === 0 ? 0 : Math.sign(raw) * Math.round(Math.abs(raw))
  return Object.is(lots, -0) ? 0 : lots
}

export function fmtLotsFromShares(shares, signed = true) {
  const normalized = sharesToLots(shares)
  if (normalized == null) return '—'
  const prefix = signed && normalized > 0 ? '+' : ''
  return `${prefix}${normalized.toLocaleString('en-US')} 張`
}

/**
 * 彙整三大法人近 N 個交易日累積買賣超（單位：張）。
 * 優先以原始股數加總後再換算張數，避免逐日四捨五入累積尾差，與快照 inst_net_20d 口徑一致。
 * dailyRows 為由舊到新的日線陣列。
 */
export function summarizeInstWindows(dailyRows = [], windows = [5, 10, 20]) {
  const safe = Array.isArray(dailyRows) ? dailyRows : []
  const sumMetric = (slice, shareKey, lotKey) => {
    if (!slice.length) return null
    const allHaveShares = slice.every((r) => isFiniteNum(r?.[shareKey]))
    if (allHaveShares) {
      const totalShares = slice.reduce((acc, r) => acc + Number(r[shareKey]), 0)
      return sharesToLots(totalShares)
    }
    const totalLots = slice.reduce((acc, r) => acc + (isFiniteNum(r?.[lotKey]) ? Number(r[lotKey]) : 0), 0)
    return Object.is(totalLots, -0) ? 0 : totalLots
  }
  return windows.map((days) => {
    const slice = safe.slice(-days)
    const startDate = slice.length ? String(slice[0].trade_date || '').slice(0, 10) : ''
    const endDate = slice.length ? String(slice[slice.length - 1].trade_date || '').slice(0, 10) : ''
    return {
      days,
      actualDays: slice.length,
      startDate,
      endDate,
      foreign: sumMetric(slice, 'foreign_shares', 'foreign_lots'),
      trust: sumMetric(slice, 'trust_shares', 'trust_lots'),
      dealer: sumMetric(slice, 'dealer_shares', 'dealer_lots'),
      total: sumMetric(slice, 'total_shares', 'total_lots'),
    }
  })
}

export function trendColor(v) {
  if (!isFiniteNum(v) || Number(v) === 0) return ''
  return Number(v) > 0 ? UP_COLOR : DOWN_COLOR
}

export function perLevelOf(pctile) {
  if (!isFiniteNum(pctile)) return null
  const p = Number(pctile)
  if (p >= 80) return { text: '偏貴', type: 'danger', effect: 'dark' }
  if (p >= 60) return { text: '略偏貴', type: 'warning', effect: 'plain' }
  if (p > 40) return { text: '合理', type: 'info', effect: 'plain' }
  if (p > 20) return { text: '略偏便宜', type: 'success', effect: 'plain' }
  return { text: '便宜', type: 'success', effect: 'dark' }
}

/**
 * 依 mv_stock_snapshot 與主動 ETF 持有資料建立頂部訊號徽章。
 * 每個徽章皆可選帶 targetTab / targetSubTab，讓使用者點擊直接跳至對應分頁。
 */
export function buildSignalBadges(stock, aetf = null) {
  if (!stock) return []
  const badges = []

  if (isFiniteNum(stock.rs_rating)) {
    const rs = Number(stock.rs_rating)
    badges.push({
      key: 'rs',
      label: `RS ${rs}`,
      type: rs >= 70 ? 'danger' : rs >= 50 ? 'warning' : 'info',
      effect: rs >= 80 ? 'dark' : 'plain',
      tooltip: '相對強度百分位排名（同類池 0–100，≥70 屬強勢股）',
      targetTab: 'tech',
    })
  }

  if (stock.trend_template) {
    badges.push({
      key: 'trend_template',
      label: '趨勢範本 ✓',
      type: 'danger',
      effect: 'dark',
      tooltip: '符合 Minervini 8 項多頭趨勢範本（站上 50/150/200MA、均線多頭、RS ≥ 70 等）',
      targetTab: 'tech',
    })
  }

  if (stock.vcp) {
    badges.push({
      key: 'vcp',
      label: 'VCP 收縮',
      type: 'danger',
      effect: 'dark',
      tooltip: '趨勢範本 + 波動收縮 + 量縮 + 貼近近 60 日平台高點',
      targetTab: 'tech',
    })
  }

  if (stock.ma_bull) {
    badges.push({
      key: 'ma_bull',
      label: '均線多頭',
      type: 'danger',
      effect: 'plain',
      tooltip: '20MA > 60MA > 120MA 多頭排列',
      targetTab: 'tech',
    })
  } else if (stock.above_ma60 != null) {
    badges.push({
      key: 'above_ma60',
      label: stock.above_ma60 ? '站季線' : '季線下',
      type: stock.above_ma60 ? 'warning' : 'success',
      effect: 'plain',
      tooltip: isFiniteNum(stock.ma60) ? `季線 60MA 約 ${Number(stock.ma60).toFixed(2)}` : '相對 60 日均線位置',
      targetTab: 'tech',
    })
  }

  if (stock.eps_yoy_accel && stock.eps_accel) {
    badges.push({
      key: 'eps_accel',
      label: '盈餘雙加速',
      type: 'danger',
      effect: 'dark',
      tooltip: '單季 EPS 連兩季季增，且 EPS 年增率逐季擴大',
      targetTab: 'fundamental',
      targetSubTab: 'profit',
    })
  } else if (stock.eps_yoy_accel) {
    badges.push({
      key: 'eps_yoy_accel',
      label: 'EPS年增加速',
      type: 'danger',
      effect: 'plain',
      tooltip: '單季 EPS 年增率較前一季擴大且為正',
      targetTab: 'fundamental',
      targetSubTab: 'profit',
    })
  } else if (stock.eps_accel) {
    badges.push({
      key: 'eps_accel',
      label: '盈餘加速',
      type: 'danger',
      effect: 'plain',
      tooltip: '單季 EPS 連續兩季走高且最新一季獲利為正',
      targetTab: 'fundamental',
      targetSubTab: 'profit',
    })
  }

  if (stock.mf_accumulate) {
    badges.push({
      key: 'mf_accumulate',
      label: '主力承接',
      type: 'danger',
      effect: 'plain',
      tooltip: `近 20 日 VPA 承接(${stock.vpa_accum_20d ?? 0}) > 出貨(${stock.vpa_distrib_20d ?? 0})，且大戶或法人進場`,
      targetTab: 'tech',
      targetSubTab: 'signals',
    })
  } else if (stock.mf_distribute) {
    badges.push({
      key: 'mf_distribute',
      label: '主力出貨警示',
      type: 'success',
      effect: 'dark',
      tooltip: `近 20 日 VPA 出貨(${stock.vpa_distrib_20d ?? 0}) > 承接(${stock.vpa_accum_20d ?? 0})，且籌碼退場`,
      targetTab: 'tech',
      targetSubTab: 'signals',
    })
  }

  const perLv = perLevelOf(stock.per_pctile)
  if (perLv) {
    badges.push({
      key: 'per_pctile',
      label: `PER位階 ${Number(stock.per_pctile).toFixed(0)}%・${perLv.text}`,
      type: perLv.type,
      effect: perLv.effect,
      tooltip: isFiniteNum(stock.per_med3y)
        ? `近 3 年本益比百分位 ${stock.per_pctile}%（中位數 ${stock.per_med3y} 倍），點看本益比河流圖`
        : '相對自身近 3 年本益比歷史分位，點看本益比河流圖',
      targetTab: 'valuation',
    })
  }

  if (aetf && Array.isArray(aetf.holders) && aetf.holders.length > 0) {
    badges.push({
      key: 'active_etf',
      label: `主動ETF ${aetf.n_issuers}家${aetf.in_basket ? '★' : ''}`,
      type: aetf.in_basket ? 'danger' : 'warning',
      effect: aetf.in_basket ? 'dark' : 'plain',
      tooltip: aetf.in_basket
        ? `被 ${aetf.n_issuers} 家投信（${aetf.n_etfs} 檔）持有，達持股籃主策略門檻，點看明細`
        : `被 ${aetf.n_issuers} 家投信（${aetf.n_etfs} 檔）持有，點看明細`,
      targetTab: 'chips',
      targetSubTab: 'active_etf',
    })
  }

  return badges
}

/**
 * 建立頂部精簡 KPI 條項目，完整保留原快照欄位並加上紅綠語意與提示。
 */
export function buildKpiItems(stock, etf = null) {
  if (!stock) return []
  const isEtf = stock.security_type === 'etf'
  const items = [
    {
      key: 'ret_3m',
      label: '近3月',
      value: fmtRatioPct(stock.ret_3m, 1, true),
      color: trendColor(stock.ret_3m),
      tooltip: isFiniteNum(stock.ret_1m) ? `近1月 ${fmtRatioPct(stock.ret_1m, 1, true)}｜近6月 ${fmtRatioPct(stock.ret_6m, 1, true)}` : '',
    },
    {
      key: 'ret_12_1',
      label: '12-1動能',
      value: fmtRatioPct(stock.ret_12_1, 1, true),
      color: trendColor(stock.ret_12_1),
      tooltip: isFiniteNum(stock.ret_12m) ? `近12月總報酬 ${fmtRatioPct(stock.ret_12m, 1, true)}` : '',
    },
    {
      key: 'above_ma60',
      label: '站季線',
      value: stock.above_ma60 == null ? '—' : stock.above_ma60 ? '是' : '否',
      color: stock.above_ma60 == null ? '' : stock.above_ma60 ? UP_COLOR : DOWN_COLOR,
      tooltip: isFiniteNum(stock.ma60) ? `60MA：${Number(stock.ma60).toFixed(2)}｜20MA：${isFiniteNum(stock.ma20) ? Number(stock.ma20).toFixed(2) : '—'}` : '',
    },
  ]

  if (isEtf && etf?.latest) {
    const pd = etf.latest.premium_discount
    items.push(
      {
        key: 'etf_nav',
        label: '淨值',
        value: etf.latest.nav ?? '—',
        color: '',
        tooltip: `淨值日：${String(etf.latest.trade_date || '').slice(0, 10)}`,
      },
      {
        key: 'etf_pd',
        label: '折溢價',
        value: isFiniteNum(pd) ? `${Number(pd) > 0 ? '+' : ''}${pd}%` : '—',
        color: trendColor(pd),
        tooltip: '折溢價 = (市價 − 淨值) / 淨值',
      },
      {
        key: 'etf_aum',
        label: '規模',
        value: isFiniteNum(etf.latest.aum) ? `${(Number(etf.latest.aum) / 1e8).toFixed(1)} 億` : '—',
        color: '',
        tooltip: isFiniteNum(etf.latest.units) ? `發行單位數：${fmtNum(etf.latest.units)}` : '',
      },
    )
  } else {
    items.push(
      {
        key: 'roe',
        label: 'ROE',
        value: isFiniteNum(stock.roe) ? fmtPct(stock.roe, 1) : '—',
        color: trendColor(stock.roe),
        tooltip: isFiniteNum(stock.gross_margin) ? `毛利率 ${fmtPct(stock.gross_margin, 1)}｜營益率 ${fmtPct(stock.op_margin, 1)}` : '',
      },
      {
        key: 'eps',
        label: '單季EPS',
        value: isFiniteNum(stock.eps) ? fmtNum(stock.eps, 2) : '—',
        color: trendColor(stock.eps),
        tooltip: isFiniteNum(stock.eps_ttm) ? `近四季合計 TTM EPS：${fmtNum(stock.eps_ttm, 2)}` : '',
      },
      {
        key: 'per',
        label: '本益比',
        value: isFiniteNum(stock.per) ? `${fmtNum(stock.per, 1)}x` : '—',
        color: '',
        tooltip: [
          isFiniteNum(stock.per_med3y) ? `3年中位 ${stock.per_med3y}x` : '',
          isFiniteNum(stock.pbr) ? `PBR ${stock.pbr}x` : '',
        ].filter(Boolean).join('｜'),
      },
    )
  }

  items.push(
    {
      key: 'dividend_yield',
      label: '殖利率',
      value: fmtPct(stock.dividend_yield, 2),
      color: '',
      tooltip: '依最新評價日之現金殖利率',
    },
    ...(isEtf
      ? []
      : [{
          key: 'rev_yoy',
          label: '營收YoY',
          value: fmtPct(stock.rev_yoy, 1, true),
          color: trendColor(stock.rev_yoy),
          tooltip: isFiniteNum(stock.rev_mom) ? `月增 MoM：${fmtPct(stock.rev_mom, 1, true)}` : '',
        }]),
    {
      key: 'inst_net_20d',
      label: '法人20日',
      value: fmtLotsFromShares(stock.inst_net_20d, true),
      color: trendColor(stock.inst_net_20d),
      tooltip: isFiniteNum(stock.inst_net_20d) ? `近 20 日三大法人合計：${fmtNum(stock.inst_net_20d, 0, true)} 股` : '',
    },
    {
      key: 'foreign_ratio',
      label: '外資持股',
      value: isFiniteNum(stock.foreign_ratio) ? fmtPct(stock.foreign_ratio, 2) : '—',
      color: '',
      tooltip: '外資及陸資持股比率',
    },
    {
      key: 'big1000_pct',
      label: '千張大戶',
      value: isFiniteNum(stock.big1000_pct) ? fmtPct(stock.big1000_pct, 2) : '—',
      sub: isFiniteNum(stock.big1000_up_weeks) && Number(stock.big1000_up_weeks) >= 2
        ? `連增${stock.big1000_up_weeks}週`
        : isFiniteNum(stock.big1000_down_weeks) && Number(stock.big1000_down_weeks) >= 2
          ? `連減${stock.big1000_down_weeks}週`
          : '',
      subColor: Number(stock.big1000_up_weeks) >= 2 ? UP_COLOR : Number(stock.big1000_down_weeks) >= 2 ? DOWN_COLOR : '',
      color: '',
      tooltip: isFiniteNum(stock.big1000_chg) ? `近 5 期變化：${fmtPct(stock.big1000_chg, 2, true)} 百分點` : '',
    },
  )

  return items
}

/**
 * 合併近 90 日 VPA 與 K 棒型態，產出最新 N 筆快覽列表與方向統計。
 */
export function summarizeRecentSignals(vpaList = [], patList = [], limit = 6) {
  const safeVpa = Array.isArray(vpaList) ? vpaList : []
  const safePat = Array.isArray(patList) ? patList : []

  const merged = [
    ...safeVpa.map((x, idx) => ({
      id: `vpa-${idx}-${x.date}-${x.name}`,
      kind: 'VPA',
      date: String(x.date || '').slice(0, 10),
      name: x.name,
      dir: x.dir || 'neutral',
      phase: x.phase || '',
    })),
    ...safePat.map((x, idx) => ({
      id: `pat-${idx}-${x.date}-${x.name}`,
      kind: 'K棒',
      date: String(x.date || '').slice(0, 10),
      name: x.name,
      dir: x.dir || 'neutral',
      phase: '',
    })),
  ].sort((a, b) => b.date.localeCompare(a.date))

  return {
    total: merged.length,
    vpaCount: safeVpa.length,
    patCount: safePat.length,
    vpaByPhase: {
      承接: safeVpa.filter((x) => x.phase === '承接').length,
      測試: safeVpa.filter((x) => x.phase === '測試').length,
      出貨: safeVpa.filter((x) => x.phase === '出貨').length,
    },
    patByDir: {
      bull: safePat.filter((x) => x.dir === 'bull').length,
      bear: safePat.filter((x) => x.dir === 'bear').length,
      neutral: safePat.filter((x) => x.dir === 'neutral').length,
    },
    recent: merged.slice(0, limit),
  }
}
