// 「選股與型態」各頁搜尋結果的族群／題材即時過濾與命中統計純函式

let _cachedThemeOptions = null
let _pendingThemeLoad = null

export async function loadThemeOptionsCached(fetcher) {
  if (_cachedThemeOptions) return _cachedThemeOptions
  if (!_pendingThemeLoad) {
    _pendingThemeLoad = Promise.resolve()
      .then(() => fetcher())
      .then((res) => {
        if (Array.isArray(res)) _cachedThemeOptions = res
        return _cachedThemeOptions || []
      })
      .catch(() => [])
      .finally(() => { _pendingThemeLoad = null })
  }
  return _pendingThemeLoad
}

export const PINNED_THEME_CODES = [
  'cpo',
  'memory',
  'networking',
  'cybersecurity',
  'leo_sat',
  'ai_server',
  'cooling',
  'tsmc',
  'pcb',
  'tpex:L000:L630',
  'tpex:L000:L100',
  'edge_ai',
  'robot',
  'biotech',
  'passive',
  'power_grid',
]

const SHORT_ALIASES = {
  'tpex:L000:L630': 'CCL',
  'tpex:L000:L100': '玻纖布',
  cpo: 'CPO',
  memory: '記憶體',
  leo_sat: '低軌衛星',
  ai_server: 'AI伺服器',
  cooling: '散熱',
  tsmc: 'CoWoS',
  pcb: 'PCB',
  pcb_material: 'PCB材料',
  ai_power: 'AI電源',
  ai_software: 'AI軟體',
  asic_ip: 'ASIC',
  chip_test: '晶片測試',
  power_grid: '重電',
  power_semi: '功率元件',
  robot: '機器人',
  defense: '國防',
  ev_tesla: '電動車',
  solar: '太陽能',
  edge_ai: '邊緣AI',
  foplp: 'FOPLP',
  passive: '被動元件',
  optics: '光學鏡頭',
  si_wafer: '矽晶圓',
  semi_material: '半導體材料',
  server_parts: '伺服器零組件',
  gpu_workstation: 'GPU工作站',
  machine_tools: '工具機',
  steel: '鋼鐵',
  networking: '網通設備',
  cybersecurity: '資安',
  biotech: '生技製藥',
  fintech_pos: '數位支付',
}

export function shortThemeName(theme) {
  if (!theme) return ''
  if (SHORT_ALIASES[theme.code]) return SHORT_ALIASES[theme.code]
  const raw = String(theme.name || '').split('>').at(-1) || ''
  return raw.split(/[（(／/]/)[0].trim() || String(theme.name || '')
}

export function rowThemeCodes(row) {
  if (!row) return []
  if (Array.isArray(row.theme_codes) && row.theme_codes.length) return row.theme_codes
  if (Array.isArray(row.display_themes) && row.display_themes.length) {
    return row.display_themes.map((t) => t.code).filter(Boolean)
  }
  return []
}

/**
 * 依選取的族群代碼（多選聯集 OR）即時過濾搜尋結果。未選取時原樣回傳。
 */
export function filterItemsByThemes(items = [], selectedCodes = []) {
  if (!Array.isArray(items) || !items.length) return items || []
  if (!Array.isArray(selectedCodes) || !selectedCodes.length) return items
  const target = new Set(selectedCodes)
  return items.filter((row) => rowThemeCodes(row).some((code) => target.has(code)))
}

/**
 * 統計目前搜尋結果各族群命中檔數，產出動態快捷膠囊與下拉分組選項。
 */
export function summarizeResultThemes(items = [], options = [], selectedCodes = [], maxChips = 12) {
  const counts = {}
  const fallbackMeta = new Map()

  for (const row of items || []) {
    const seenInRow = new Set()
    for (const code of rowThemeCodes(row)) {
      if (!code || seenInRow.has(code)) continue
      seenInRow.add(code)
      counts[code] = (counts[code] || 0) + 1
    }
    for (const dt of row?.display_themes || []) {
      if (dt?.code && !fallbackMeta.has(dt.code)) {
        fallbackMeta.set(dt.code, {
          code: dt.code,
          name: dt.full_name || dt.name,
          layer: dt.layer || 3,
          n: null,
        })
      }
    }
  }

  const byCode = new Map()
  for (const opt of options || []) {
    if (opt?.code) byCode.set(opt.code, opt)
  }
  for (const [code, meta] of fallbackMeta.entries()) {
    if (!byCode.has(code)) byCode.set(code, meta)
  }

  const selectedSet = new Set(selectedCodes || [])
  const chipList = []
  const added = new Set()

  const pushChip = (code) => {
    if (!code || added.has(code)) return
    const meta = byCode.get(code)
    if (!meta && !SHORT_ALIASES[code]) return
    added.add(code)
    const obj = meta || { code, name: SHORT_ALIASES[code], layer: 3, n: null }
    chipList.push({
      code,
      name: shortThemeName(obj),
      fullName: obj.name || SHORT_ALIASES[code],
      layer: obj.layer || 3,
      count: counts[code] || 0,
      totalMembers: obj.n ?? null,
      selected: selectedSet.has(code),
    })
  }

  // 1) 已選取的族群一定保留在最前面（即使切換條件後變成 0 檔也能一眼看到並取消）
  for (const code of selectedCodes || []) pushChip(code)

  // 2) 本次搜尋結果有命中的 L3 市場題材（＋ CCL／玻纖布），依命中檔數由多到少排序
  const hitPrimary = [...byCode.values()]
    .filter((t) => (t.layer === 3 || t.code === 'tpex:L000:L630' || t.code === 'tpex:L000:L100') && (counts[t.code] || 0) > 0)
    .sort((a, b) => (counts[b.code] - counts[a.code]) || shortThemeName(a).localeCompare(shortThemeName(b), 'zh-Hant'))
  for (const t of hitPrimary) {
    if (chipList.length >= maxChips) break
    pushChip(t.code)
  }

  // 3) 若命中題材不足 maxChips，補上常用重點題材（CPO、記憶體、低軌衛星等）方便一鍵點選確認
  for (const code of PINNED_THEME_CODES) {
    if (chipList.length >= maxChips) break
    pushChip(code)
  }

  const buildGroup = (layer) =>
    [...byCode.values()]
      .filter((t) => t.layer === layer)
      .map((t) => ({
        ...t,
        shortName: shortThemeName(t),
        hitCount: counts[t.code] || 0,
      }))
      .sort((a, b) => (b.hitCount - a.hitCount) || String(a.name).localeCompare(String(b.name), 'zh-Hant'))

  return {
    counts,
    chips: chipList,
    groups: [
      { label: '市場題材（L3）', items: buildGroup(3) },
      { label: '櫃買產業鏈節點（L2）', items: buildGroup(2) },
    ].filter((g) => g.items.length > 0),
  }
}
