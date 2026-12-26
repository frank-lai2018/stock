// 常用入口與每日熱度分開：常用不隨排行消失，熱門只認有效的 L3 市場題材。
export const COMMON_THEME_CODES = [
  'memory', 'tpex:L000:L630', 'tpex:L000:L100', 'pcb', 'cpo', 'tsmc', 'ai_server', 'cooling',
  'passive', 'networking', 'cybersecurity', 'ai_software', 'edge_ai', 'robot', 'biotech',
]
const ALIASES = { 'tpex:L000:L630': 'CCL／銅箔基板', 'tpex:L000:L100': '玻纖布' }
export const themeName = theme => ALIASES[theme.code] || theme.name

export function hotThemeShortcuts(options, ranking, referenceDate = null, limit = 8) {
  const asOf = ranking?.as_of || null
  if (!asOf || !Array.isArray(ranking?.rows)) return { status: 'unavailable', asOf, items: [] }
  if (referenceDate && referenceDate !== asOf) return { status: 'stale', asOf, items: [] }
  const byCode = new Map(options.filter(t => t.layer === 3).map(t => [t.code, t]))
  const seen = new Set()
  const items = [...ranking.rows]
    .filter(t => byCode.has(t.code) && Number.isFinite(Number(t.heat_rank)) && Number(t.heat_rank) > 0)
    .sort((a, b) => Number(a.heat_rank) - Number(b.heat_rank) || a.code.localeCompare(b.code))
    .filter(t => { if (seen.has(t.code)) return false; seen.add(t.code); return true })
    .slice(0, limit)
    .map(t => ({ ...byCode.get(t.code), heat_rank: Number(t.heat_rank), heat_score: t.heat_score,
      ret_5d: t.ret_5d, ret_20d: t.ret_20d, breadth_ma20: t.breadth_ma20 }))
  return { status: items.length ? 'ready' : 'empty', asOf, items }
}
