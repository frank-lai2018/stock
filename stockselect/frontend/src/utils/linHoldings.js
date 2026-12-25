/** 「手上的股票該不該賣」表格用的文字；資料來自 /api/lin-screener/holdings。 */

export const price = (v) =>
  v == null ? '—' : Number(v).toLocaleString('zh-TW', { maximumFractionDigits: 2 })

export const signed = (v) => (v == null ? '—' : `${v > 0 ? '+' : ''}${Number(v).toFixed(1)}%`)

export const day = (v, now) => {
  const text = String(v ?? '')
  return text.slice(0, 4) === String(now ?? '').slice(0, 4) ? text.slice(5).replace('-', '/') : text.replaceAll('-', '/')
}

/** 每一筆的結論：標籤、顏色與理由。 */
export function verdict(row, now) {
  if (row.state === 'sell') return { label: `${day(row.since, now)} 起該賣`, type: 'danger', why: row.why }
  if (row.state === 'hold') {
    return {
      label: '續抱',
      type: 'success',
      why: `收盤再跌 ${Math.abs(row.room_pct).toFixed(1)}%，到 ${price(row.sell_close)} 就該賣`,
    }
  }
  if (row.state === 'waiting') return { label: '還沒檢查', type: 'info', why: '買進日的行情今晚才更新' }
  return { label: '無法檢查', type: 'warning', why: '' }
}

/** 幾檔該賣、幾檔續抱；同一檔有一筆該賣就算該賣。 */
export function count(rows) {
  const sell = new Set(rows.filter((r) => r.state === 'sell').map((r) => r.stock))
  const hold = new Set(rows.filter((r) => r.state === 'hold' && !sell.has(r.stock)).map((r) => r.stock))
  return { sell: sell.size, hold: hold.size, all: new Set(rows.map((r) => r.stock)).size }
}
