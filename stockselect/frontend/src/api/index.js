import axios from 'axios'

const api = axios.create({ baseURL: '/api', withCredentials: true })
export const getLinScreener = (asof) => api.get('/lin-screener', { params: { asof }, timeout: 120000 }).then(r => r.data)
export const getLinForward = () => api.get('/lin-screener/forward', { timeout: 60000 }).then(r => r.data)
export const getLinQuota = (asof) => api.get('/lin-screener/quota', { params: { asof } }).then(r => r.data)
export const getLinPredictions = (asof) => api.get('/lin-screener/predictions', { params: { asof } }).then(r => r.data)
export const addLinSlip = (body) => api.post('/lin-screener/predictions/slips', body)
export const voidLinSlip = (id) => api.delete('/lin-screener/predictions/slips/' + id)
export const getLinHoldings = () => api.get('/lin-screener/holdings', { timeout: 60000 }).then(r => r.data)
export const getBrooks = () => api.get('/brooks').then(r => r.data)
export const getMemory = () => api.get('/memory').then(r => r.data)
export const importMemory = (content, preview) => api.post('/memory/import', { content, preview }).then(r => r.data)
export const scanMemory = () => api.post('/memory/scan', {}).then(r => r.data)
export const fetchMemoryOnline = (mode = 'all', preview = false, allow_source_switch = false) =>
  api.post('/memory/fetch', { mode, preview, allow_source_switch }, { timeout: 60000 }).then(r => r.data)
export const getBrokerFlowStatus = () => api.get('/broker-flow/status').then(r => r.data)
export const importBrokerFlowCSV = (body) => api.post('/broker-flow/import', body).then(r => r.data)
export const scanBrokerInbox = () => api.post('/broker-flow/scan-inbox', {}, { timeout: 60000 }).then(r => r.data)
export const importBrokerFlowAuto = (body) => api.post('/broker-flow/import-auto', body, { timeout: 60000 }).then(r => r.data)
export const refreshBrokerRankings = (body = {}) => api.post('/broker-flow/refresh-rankings', body, { timeout: 180000 }).then(r => r.data)

let unauthorizedHandler = null
export function registerUnauthorizedHandler(fn) {
  unauthorizedHandler = typeof fn === 'function' ? fn : null
}

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error?.response?.status
    const url = String(error?.config?.url || '')
    if (status === 401 && !url.startsWith('/auth/') && unauthorizedHandler) {
      unauthorizedHandler(error)
    }
    return Promise.reject(error)
  },
)

// 認證（HttpOnly Cookie Session）
export const getAuthMe = () => api.get('/auth/me').then((r) => r.data)
export const loginAuth = (payload) => api.post('/auth/login', payload).then((r) => r.data)
export const registerAuth = (payload) => api.post('/auth/register', payload).then((r) => r.data)
export const logoutAuth = () => api.post('/auth/logout').then((r) => r.data)
export const changePasswordAuth = (payload) => api.post('/auth/change-password', payload).then((r) => r.data)
// 管理員帳號管理（僅 admin）
export const getAdminUsers = () => api.get('/auth/admin/users').then((r) => r.data)
export const adminCreateUser = (payload) => api.post('/auth/admin/users', payload).then((r) => r.data)
export const adminResetPassword = (userId, new_password) =>
  api.post(`/auth/admin/users/${userId}/reset-password`, { new_password }).then((r) => r.data)
export const adminSetUserActive = (userId, is_active) =>
  api.patch(`/auth/admin/users/${userId}/active`, { is_active }).then((r) => r.data)
export const adminUpdateSettings = (payload) => api.put('/auth/admin/settings', payload).then((r) => r.data)
// LINE 通知的總開關（僅 admin）
export const getLineSwitch = () => api.get('/line').then((r) => r.data)
export const setLineSwitch = (on) => api.put('/line', { on }).then((r) => r.data)

export const getDeepPullback = () => api.get('/lin-streams/deep-pullback').then(r => r.data)

export const getLinStreams = (since) => api.get('/lin-streams', { params: { since: since || undefined } }).then(r => r.data)
export const syncLinStreams = () => api.post('/lin-streams/sync').then(r => r.data)

export const getDataHealth = () => api.get('/health/data').then(r => r.data)
export const getDecisionSnapshot = (params = {}, config = {}) => api.get('/screen/daily-decision/snapshot', { ...config, params }).then(r => r.data)
export const getWalkForward = () => api.get('/screen/daily-decision/walk-forward').then(r => r.data)

export const getStrategies = () => api.get('/strategies').then((r) => r.data)
export const getIndustries = () => api.get('/industries').then((r) => r.data)
export const searchStocks = (q) => api.get('/search', { params: { q } }).then((r) => r.data)
export const getMarketOverview = () => api.get('/market/overview').then((r) => r.data)
export const getMarketIndex = (days = 120, index_id = 'TAIEX') =>
  api.get('/market/index', { params: { days, index_id } }).then((r) => r.data)
export const getMovers = (type = 'gainers', limit = 15) =>
  api.get('/market/movers', { params: { type, limit } }).then((r) => r.data)
export const getMarketMargin = (days = 20, market = 'ALL') =>
  api.get('/market/margin', { params: { days, market } }).then((r) => r.data)
export const getSectors = (market = '上市') =>
  api.get('/market/sectors', { params: { market } }).then((r) => r.data)
export const getMoneyflow = (market = '上市') =>
  api.get('/market/moneyflow', { params: { market } }).then((r) => r.data)
// 族群熱度（L3 市場題材 / L2 櫃買產業鏈節點；見 族群分類設計.md）
export const getThemeRanking = (layer = 3, limit = 50, config = {}) =>
  api.get('/themes/ranking', { ...config, params: { layer, limit } }).then((r) => r.data)
export const getThemeHeatmap = (layer = 3, { days = 20, top = 20, metric = 'heat_score' } = {}) =>
  api.get('/themes/heatmap', { params: { layer, days, top, metric } }).then((r) => r.data)
export const getThemeMembers = (code) => api.get('/themes/members', { params: { code } }).then((r) => r.data)
export const getThemeToday = (top = 10) => api.get('/themes/today', { params: { top } }).then((r) => r.data)
export const getStockThemes = (stock_id) => api.get('/themes/of', { params: { stock_id } }).then((r) => r.data)
export const getThemeOptions = (config = {}) => api.get('/themes/options', config).then((r) => r.data)
export const getUsThemeCompare = () => api.get('/themes/us-compare').then((r) => r.data)
// 主動式 ETF 每日進出（已扣全面等比例增減；見 主動ETF追蹤設計.md）
export const getActiveEtfOverview = () => api.get('/active-etf/overview').then((r) => r.data)
export const getActiveEtfConsensus = ({ date, days = 1, side = 'buy', limit = 50 } = {}) =>
  api.get('/active-etf/consensus', { params: { date, days, side, limit } }).then((r) => r.data)
export const getActiveEtfFund = (etfId, date) =>
  api.get(`/active-etf/fund/${etfId}`, { params: { date } }).then((r) => r.data)
export const getActiveEtfStock = (stockId, days = 120) =>
  api.get(`/active-etf/stock/${stockId}`, { params: { days } }).then((r) => r.data)
export const getActiveEtfToday = (top = 5) => api.get('/active-etf/today', { params: { top } }).then((r) => r.data)
export const getActiveEtfBacktest = () => api.get('/active-etf/backtest').then((r) => r.data)
export const getActiveEtfBacktestEvents = (signal, horizon = 20, limit = 100) =>
  api.get('/active-etf/backtest/events', { params: { signal, horizon, limit } }).then((r) => r.data)
export const getActiveEtfBasket = () => api.get('/active-etf/basket').then((r) => r.data)
export const getActiveEtfRelative = ({ date, window = 20, side = 'up', limit = 40 } = {}) =>
  api.get('/active-etf/relative', { params: { date, window, side, limit } }).then((r) => r.data)
export const getActiveEtfVsTrust = ({ date, top = 15, days = 60 } = {}) =>
  api.get('/active-etf/vs-trust', { params: { date, top, days } }).then((r) => r.data)
export const runScreen = (payload) => api.post('/screen', payload).then((r) => r.data)
export const screenBreakout = (params = {}) =>
  api.get('/screen/pattern-breakout', { params }).then((r) => r.data)
export const getBreakoutRanking = (params = {}) =>
  api.get('/screen/breakout-ranking', { params }).then((r) => r.data)
export const getDailyDecision = (params = {}, config = {}) =>
  api.get('/screen/daily-decision', { ...config, params }).then((r) => r.data)
export const getAgentStatus = () => api.get('/agent/status').then((r) => r.data)
export const runAgentResearch = ({ use_ai = false, search_news = true, refresh_news = false } = {}) =>
  api.post('/agent/run', { use_ai, search_news, refresh_news }).then((r) => r.data)
export const getDailyDecisionHistory = (params = {}) =>
  api.get('/screen/daily-decision/history', { params }).then((r) => r.data)
export const getDecisionResearch = (lotSize = 1) =>
  api.get('/screen/daily-decision/research', { params: { lot_size: lotSize } }).then((r) => r.data)
export const getDecisionResearchStatus = () =>
  api.get('/screen/daily-decision/research/status', { timeout: 15000 }).then((r) => r.data)
export const runDecisionResearch = (params = {}) =>
  api.post('/screen/daily-decision/research/run', params, { timeout: 15000 }).then((r) => r.data)
export const getGrowthResearch = () =>
  api.get('/screen/daily-decision/growth-research').then((r) => r.data)
export const getFactorResearch = () =>
  api.get('/screen/daily-decision/factor-research').then((r) => r.data)
// 週線突破（實驗）：週線趨勢＋週收盤突破，日線找進場點
export const getWeeklyBreakout = (params = {}) =>
  api.get('/screen/weekly-breakout', { params }).then((r) => r.data)
export const getPriceActionDecisions = (params = {}) =>
  api.get('/screen/price-action', { params }).then((r) => r.data)
export const getBreakoutPatterns = (group = 'bottom') =>
  api.get('/screen/breakout-patterns', { params: { group } }).then((r) => r.data)
export const getPatternBacktest = () => api.get('/screen/backtest').then((r) => r.data)
export const getPatternBacktestEvents = (pattern, limit = 200) =>
  api.get('/screen/backtest/events', { params: { pattern, limit } }).then((r) => r.data)
export const getStock = (id) => api.get(`/stock/${id}`).then((r) => r.data)
export const getPrices = (id, { tf = 'D', bars = 250, adj = 1, with_cost = false } = {}) =>
  api.get(`/stock/${id}/prices`, { params: { tf, bars, adj, with_cost } }).then((r) => r.data)
export const refreshMainCost = (id) => api.post(`/stock/${id}/main-cost`, {}, { timeout: 30000 }).then((r) => r.data)
export const getChips = (id, days = 60) =>
  api.get(`/stock/${id}/chips`, { params: { days } }).then((r) => r.data)
export const getMargin = (id, tf = 'D', bars = 60) =>
  api.get(`/stock/${id}/margin`, { params: { tf, bars } }).then((r) => r.data)
export const getInstTrades = (id, tf = 'D', bars = 60) =>
  api.get(`/stock/${id}/inst`, { params: { tf, bars } }).then((r) => r.data)
export const getFundamentals = (id) =>
  api.get(`/stock/${id}/fundamentals`).then((r) => r.data)
export const getProfitability = (id, quarters = 20) =>
  api.get(`/stock/${id}/profitability`, { params: { quarters } }).then((r) => r.data)
export const getHolders = (id, weeks = 104) =>
  api.get(`/stock/${id}/holders`, { params: { weeks } }).then((r) => r.data)
export const getHoldersReport = (id, weeks = 104) =>
  api.get(`/stock/${id}/holders/report`, { params: { weeks } }).then((r) => r.data)
export const getValuation = (id, years = 3) =>
  api.get(`/stock/${id}/valuation`, { params: { years } }).then((r) => r.data)
export const getGrowthRank = (params = {}) =>
  api.get('/screen/growth', { params }).then((r) => r.data)
export const getPatterns = () => api.get('/patterns').then((r) => r.data)
export const screenPattern = (pattern, limit = 100) =>
  api.get('/screen/pattern', { params: { pattern, limit } }).then((r) => r.data)
export const getStockPatterns = (id, days = 90) =>
  api.get(`/stock/${id}/patterns`, { params: { days } }).then((r) => r.data)
export const getLevels = (id, bars = 120, tf = 'D') =>
  api.get(`/stock/${id}/levels`, { params: { bars, tf } }).then((r) => r.data)
export const getStockVpa = (id, days = 90) =>
  api.get(`/stock/${id}/vpa`, { params: { days } }).then((r) => r.data)
export const getDividends = (id) =>
  api.get(`/stock/${id}/dividends`).then((r) => r.data)
export const getEtfInfo = (id) =>
  api.get(`/stock/${id}/etf`).then((r) => r.data)

// K 線手繪（趨勢線/水平線/通道/費波）：依 股票+週期+還原 分組
export const getDrawings = (stock_id, period = 'D', adj = true) =>
  api.get('/drawings', { params: { stock_id, period, adj } }).then((r) => r.data)
export const addDrawing = (payload) => api.post('/drawings', payload).then((r) => r.data)
export const updateDrawing = (id, payload) => api.put(`/drawings/${id}`, payload).then((r) => r.data)
export const deleteDrawing = (id) => api.delete(`/drawings/${id}`).then((r) => r.data)
export const getDrawingAlerts = (band = 0.02) =>
  api.get('/drawings/alerts', { params: { band } }).then((r) => r.data)
export const clearDrawings = (stock_id, period = 'D', adj = true) =>
  api.delete('/drawings', { params: { stock_id, period, adj } }).then((r) => r.data)

// 持股診斷 / 交易帳
export const getPortfolio = (year) =>
  api.get('/portfolio', { params: year ? { year } : {} }).then((r) => r.data)
export const getTradeReview = () => api.get('/trades/review').then((r) => r.data)
export const getTrades = (year) =>
  api.get('/trades', { params: year ? { year } : {} }).then((r) => r.data)
export const getStockTrades = (stockId) =>
  api.get('/trades', { params: { stock_id: stockId } }).then((r) => r.data)
export const addTrade = (t) => api.post('/trades', t).then((r) => r.data)
export const deleteTrade = (id) => api.delete(`/trades/${id}`).then((r) => r.data)

// 自選股（自建分類 + 成員）
// 看圖練習器
export const newDrill = (bars = 120, horizon = 20) =>
  api.post('/drill/new', null, { params: { bars, horizon } }).then((r) => r.data)
export const answerDrill = (id, payload) => api.post(`/drill/${id}/answer`, payload).then((r) => r.data)
export const revealDrill = (id) => api.post(`/drill/${id}/reveal`).then((r) => r.data)
export const getDrillStats = () => api.get('/drill/stats').then((r) => r.data)
export const getDrillHistory = (limit = 50) =>
  api.get('/drill/history', { params: { limit } }).then((r) => r.data)

export const getWatchCategories = () => api.get('/watchlist/categories').then((r) => r.data)
export const addWatchCategory = (name) => api.post('/watchlist/categories', { name }).then((r) => r.data)
export const renameWatchCategory = (id, name) =>
  api.put(`/watchlist/categories/${id}`, { name }).then((r) => r.data)
export const deleteWatchCategory = (id) => api.delete(`/watchlist/categories/${id}`).then((r) => r.data)
export const getWatchItems = (cid) => api.get(`/watchlist/${cid}/items`).then((r) => r.data)
export const addWatchItem = (payload) => api.post('/watchlist/items', payload).then((r) => r.data)
export const addWatchItemsBulk = (payload) =>
  api.post('/watchlist/items/bulk', payload).then((r) => r.data)
export const deleteWatchItem = (id) => api.delete(`/watchlist/items/${id}`).then((r) => r.data)
// 自選股的決策檢視：規則同裸K決策／突破決策頁的「指定個股分析」，沒有訊號的也列（decision=null）
export const getWatchPriceAction = (cid, params = {}) =>
  api.get(`/watchlist/${cid}/price-action`, { params }).then((r) => r.data)
export const getWatchBreakout = (cid, params = {}) =>
  api.get(`/watchlist/${cid}/breakout`, { params }).then((r) => r.data)

export default api
