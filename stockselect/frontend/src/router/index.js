import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '../views/HomeView.vue'
import { useAuthStore } from '../stores/auth'
import { resolveAuthNavigation } from '../utils/authGuard'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: HomeView },
    { path: '/login', name: 'login', component: () => import('../views/LoginView.vue'), meta: { guestOnly: true } },
    { path: '/lin-streams', name: 'lin-streams', component: () => import('../views/LinStreamsView.vue') },
    { path: '/lin-screener', name: 'lin-screener', component: () => import('../views/LinScreenerView.vue') },
    { path: '/lin-overview', name: 'lin-overview', component: () => import('../views/LinOverviewView.vue') },
    { path: '/brooks', name: 'brooks', component: () => import('../views/BrooksView.vue') },
    { path: '/daily-decision', name: 'daily-decision', component: () => import('../views/DailyDecisionView.vue') },
    { path: '/screener', name: 'screener', component: () => import('../views/ScreenerView.vue') },
    { path: '/themes', name: 'themes', component: () => import('../views/ThemeView.vue') },
    { path: '/memory', name: 'memory', component: () => import('../views/MemoryView.vue') },
    { path: '/us-themes', name: 'us-themes', component: () => import('../views/UsThemeView.vue') },
    { path: '/active-etf', name: 'active-etf', component: () => import('../views/ActiveEtfView.vue') },
    { path: '/patterns', name: 'patterns', component: () => import('../views/PatternScreenerView.vue') },
    { path: '/breakout', name: 'breakout', component: () => import('../views/BreakoutView.vue') },
    { path: '/breakout-decision', name: 'breakout-decision', component: () => import('../views/BreakoutDecisionView.vue') },
    { path: '/price-action', name: 'price-action', component: () => import('../views/PriceActionDecisionView.vue') },
    { path: '/weekly-breakout', name: 'weekly-breakout', component: () => import('../views/WeeklyBreakoutView.vue') },
    { path: '/toppattern', name: 'toppattern', component: () => import('../views/TopPatternView.vue') },
    { path: '/continuation', name: 'continuation', component: () => import('../views/ContinuationView.vue') },
    { path: '/near-breakout', name: 'near-breakout', component: () => import('../views/NearBreakoutView.vue') },
    { path: '/growth', name: 'growth', component: () => import('../views/GrowthView.vue') },
    { path: '/backtest', name: 'backtest', component: () => import('../views/BacktestView.vue') },
    { path: '/watchlist', name: 'watchlist', component: () => import('../views/WatchlistView.vue') },
    { path: '/portfolio', name: 'portfolio', component: () => import('../views/PortfolioView.vue'), meta: { requiresAuth: true } },
    { path: '/review', name: 'review', component: () => import('../views/TradeReviewView.vue'), meta: { requiresAuth: true } },
    { path: '/admin/users', name: 'admin-users', component: () => import('../views/AdminUsersView.vue'), meta: { requiresAuth: true, requiresAdmin: true } },
    { path: '/drill', name: 'drill', component: () => import('../views/DrillView.vue') },
    { path: '/stock/:id', name: 'stock', component: () => import('../views/StockDetailView.vue') },
  ],
})

router.beforeEach(async (to) => {
  if (!to.meta?.requiresAuth && !to.meta?.requiresAdmin && !to.meta?.guestOnly) return true
  const auth = useAuthStore()
  await auth.ensureChecked()
  return resolveAuthNavigation(to, auth.authenticated, auth.user?.role)
})

export default router
