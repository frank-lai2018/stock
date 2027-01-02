// 全站頂部導覽列結構與群組定義（供 App.vue Mega Menu 與單元測試共用）

export const DIRECT_NAV_LINKS = [
  { path: '/', label: '首頁' },
  { path: '/daily-decision', label: '今日決策中心' },
]

export function buildNavGroups({ hasLinStreams = false } = {}) {
  const marketItems = [
    { path: '/themes', icon: '🔥', label: '族群熱度', desc: '市場題材與產業鏈排行、20 日輪動熱力圖' },
    { path: '/memory', icon: '💾', label: '記憶體報價', desc: '現貨與合約走勢、台股疊圖、月營收與法人買賣超' },
    { path: '/us-themes', icon: '🌎', label: '美台題材', desc: '美股昨晚強勢籃子、20 日強弱四象限' },
    { path: '/active-etf', icon: '🏦', label: '主動 ETF', desc: '主動式 ETF 每日進出、共識排行與超額表現' },
  ]
  if (hasLinStreams) {
    marketItems.push({
      path: '/lin-streams',
      icon: '📺',
      label: '強哥直播研究',
      desc: '直播標記區間、影片證據與深度回檔觀察',
    })
  }

  return [
    {
      key: 'market',
      label: '市場與題材',
      cols: 2,
      width: 480,
      sections: [
        { title: '資金與題材輪動', items: marketItems },
      ],
    },
    {
      key: 'screen',
      label: '選股與型態',
      cols: 3,
      width: 760,
      sections: [
        {
          title: '條件選股',
          items: [
            { path: '/screener', icon: '🎛️', label: '多因子選股器', desc: '動能、財報、估值、籌碼與磚形圖自訂篩選' },
            { path: '/lin-screener', icon: '🔎', label: '強哥雙策略', desc: '週線突破雙策略、研究基準、週間預熱、熟股／新股觀察、前瞻對帳與持股出場檢查' },
            { path: '/lin-overview', icon: '📚', label: '強哥研究總整理', desc: '每週怎麼做、兩套名單的成績、測過沒用的清單與各輪報告' },
            { path: '/brooks', icon: '🧺', label: 'Brooks 月選', desc: '每月一籃平穩強勢股，另有每日短線名單與實際紀錄' },
            { path: '/growth', icon: '📈', label: '財報成長', desc: '月營收與季度 EPS 成長動能排行' },
            { path: '/patterns', icon: '🕯️', label: '型態選股', desc: '單日與多日陰陽線 K 棒型態掃描' },
          ],
        },
        {
          title: '波段型態掃描',
          items: [
            { path: '/breakout', icon: '🚀', label: '型態突破', desc: '剛收盤突破頸線的底部反轉候選' },
            { path: '/continuation', icon: '📐', label: '整理突破', desc: '上升趨勢中段整理後的再突破' },
            { path: '/near-breakout', icon: '👀', label: '接近突破', desc: '距離關鍵頸線一步之遙的觀察清單' },
            { path: '/toppattern', icon: '⚠️', label: '頭部反轉', desc: '跌破頸線的偏空反轉警戒名單' },
          ],
        },
        {
          title: '策略決策與回測',
          items: [
            { path: '/breakout-decision', icon: '🎯', label: '突破決策', desc: '五面向評分、參考停損與風報比評估' },
            { path: '/price-action', icon: '⚡', label: '裸 K 決策', desc: '價格行為結構與觸發價／作廢價計畫' },
            { path: '/weekly-breakout', icon: '📅', label: '週線突破', desc: '週線大格局突破搭配日線找進場點' },
            { path: '/backtest', icon: '🧪', label: '型態回測', desc: '各波段型態歷史勝率與期望報酬統計' },
          ],
        },
      ],
    },
    {
      key: 'trade',
      label: '自選與交易',
      cols: 2,
      width: 480,
      sections: [
        {
          title: '追蹤、持股與練習',
          items: [
            { path: '/watchlist', icon: '⭐', label: '自選股', desc: '自建觀察分類、即時追蹤與決策檢視' },
            { path: '/portfolio', icon: '🩺', label: '持股診斷', desc: '未平倉診斷、停利停損監控與交易紀錄', requiresAuth: true },
            { path: '/review', icon: '📊', label: '交易復盤', desc: '已實現勝率、賺賠比與進場情境分析', requiresAuth: true },
            { path: '/drill', icon: '🎮', label: '看圖練習', desc: '隨機歷史 K 線盲測與操作勝率訓練' },
          ],
        },
      ],
    },
  ]
}

export function countGroupItems(group) {
  return (group?.sections || []).reduce((sum, sec) => sum + (sec.items?.length || 0), 0)
}

export function findActiveGroupKey(groups, currentPath) {
  for (const g of groups || []) {
    for (const sec of g.sections || []) {
      if ((sec.items || []).some((item) => item.path === currentPath)) {
        return g.key
      }
    }
  }
  return null
}
