<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import LineSwitch from './components/LineSwitch.vue'
import SearchBox from './components/SearchBox.vue'
import { useAuthStore } from './stores/auth'
import { useLineStore } from './stores/line'
import { registerUnauthorizedHandler } from './api'
import {
  DIRECT_NAV_LINKS,
  buildNavGroups,
  countGroupItems,
  findActiveGroupKey,
} from './utils/navConfig'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const line = useLineStore()

const navGroups = computed(() => buildNavGroups({ hasLinStreams: router.hasRoute('lin-streams') }))
const activeGroupKey = computed(() => findActiveGroupKey(navGroups.value, route.path))

// Mega Menu 展開控制（同時支援滑鼠移入、點擊切換、Esc 與點擊外部關閉）
const openGroup = ref(null)
const navRef = ref(null)
let openTimer = null
let closeTimer = null

function clearTimers() {
  if (openTimer) { clearTimeout(openTimer); openTimer = null }
  if (closeTimer) { clearTimeout(closeTimer); closeTimer = null }
}

function scheduleOpen(key) {
  clearTimers()
  if (openGroup.value === key) return
  openTimer = setTimeout(() => { openGroup.value = key }, openGroup.value ? 0 : 60)
}

function scheduleClose() {
  clearTimers()
  closeTimer = setTimeout(() => { openGroup.value = null }, 150)
}

function toggleGroup(key) {
  clearTimers()
  openGroup.value = openGroup.value === key ? null : key
}

function navigateTo(path) {
  clearTimers()
  openGroup.value = null
  if (route.path !== path) router.push(path)
}

function onDocClick(e) {
  if (openGroup.value && navRef.value && !navRef.value.contains(e.target)) {
    openGroup.value = null
  }
}

function onDocKeydown(e) {
  if (e.key === 'Escape' && openGroup.value) openGroup.value = null
}

watch(() => route.fullPath, () => { openGroup.value = null })

// LINE 通知開關：管理者登入後先讀一次，關著時帳號按鈕上看得到，免得關了忘記
const lineDialogVisible = ref(false)
const lineOff = computed(() => auth.isAdmin && line.on === false)
watch(() => auth.isAdmin, (yes) => { if (yes) line.load().catch(() => {}) }, { immediate: true })

const pwDialogVisible = ref(false)
const pwSubmitting = ref(false)
const pwForm = ref({ current_password: '', new_password: '', confirm_password: '' })

onMounted(() => {
  auth.ensureChecked()
  registerUnauthorizedHandler(() => {
    auth.clearSession()
    if (route.meta?.requiresAuth && route.path !== '/login') {
      router.replace({ path: '/login', query: { redirect: route.fullPath } })
    }
  })
  document.addEventListener('click', onDocClick)
  document.addEventListener('keydown', onDocKeydown)
})

onBeforeUnmount(() => {
  clearTimers()
  document.removeEventListener('click', onDocClick)
  document.removeEventListener('keydown', onDocKeydown)
})

function goLogin() {
  const redirect = route.path !== '/login' ? route.fullPath : '/portfolio'
  router.push({ path: '/login', query: { redirect } })
}

async function handleUserCmd(cmd) {
  if (cmd === 'portfolio') {
    router.push('/portfolio')
  } else if (cmd === 'review') {
    router.push('/review')
  } else if (cmd === 'admin-users') {
    router.push('/admin/users')
  } else if (cmd === 'line') {
    lineDialogVisible.value = true
  } else if (cmd === 'password') {
    pwForm.value = { current_password: '', new_password: '', confirm_password: '' }
    pwDialogVisible.value = true
  } else if (cmd === 'logout') {
    await auth.logout()
    ElMessage.success('已登出')
    if (route.meta?.requiresAuth) {
      router.replace({ path: '/login', query: { redirect: route.fullPath } })
    }
  }
}

async function submitPasswordChange() {
  if (!pwForm.value.current_password || !pwForm.value.new_password) {
    ElMessage.warning('請填寫目前密碼與新密碼')
    return
  }
  if (pwForm.value.new_password.length < 8) {
    ElMessage.warning('新密碼至少需要 8 碼')
    return
  }
  if (pwForm.value.new_password !== pwForm.value.confirm_password) {
    ElMessage.warning('兩次輸入的新密碼不一致')
    return
  }
  pwSubmitting.value = true
  try {
    await auth.changePassword({
      current_password: pwForm.value.current_password,
      new_password: pwForm.value.new_password,
    })
    ElMessage.success('密碼已更新')
    pwDialogVisible.value = false
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '修改密碼失敗')
  } finally {
    pwSubmitting.value = false
  }
}
</script>

<template>
  <el-container class="app-shell">
    <el-header class="app-header">
      <button type="button" class="brand-btn" @click="navigateTo('/')">
        <span class="brand-icon">📈</span>
        <span class="brand-text">台股選股系統</span>
      </button>

      <nav ref="navRef" class="top-nav" aria-label="主導覽列">
        <!-- 單頁直達入口 -->
        <button
          v-for="link in DIRECT_NAV_LINKS"
          :key="link.path"
          type="button"
          class="nav-link"
          :class="{ active: route.path === link.path }"
          @click="navigateTo(link.path)"
        >
          {{ link.label }}
        </button>

        <span class="nav-divider" aria-hidden="true"></span>

        <!-- 分組下拉選單（附數量徽章、明顯箭頭與多分欄說明面板） -->
        <div
          v-for="group in navGroups"
          :key="group.key"
          class="nav-group"
          @mouseenter="scheduleOpen(group.key)"
          @mouseleave="scheduleClose"
        >
          <button
            type="button"
            class="nav-trigger"
            :class="{
              active: activeGroupKey === group.key,
              open: openGroup === group.key,
            }"
            :aria-expanded="openGroup === group.key"
            aria-haspopup="menu"
            @click.stop="toggleGroup(group.key)"
          >
            <span>{{ group.label }}</span>
            <span class="group-count">{{ countGroupItems(group) }}</span>
            <svg
              class="chevron"
              :class="{ rotated: openGroup === group.key }"
              viewBox="0 0 16 16"
              width="13"
              height="13"
              fill="none"
              aria-hidden="true"
            >
              <path
                d="M3.75 6.25L8 10.5L12.25 6.25"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </button>

          <transition name="mega-fade">
            <div
              v-if="openGroup === group.key"
              class="mega-panel"
              :class="[`cols-${group.cols}`, { 'align-right': group.key === 'trade' }]"
              :style="{ '--mega-width': group.width + 'px' }"
              role="menu"
              @mouseenter="clearTimers"
              @mouseleave="scheduleClose"
            >
              <div class="mega-grid" :class="`sections-${group.sections.length}`">
                <div
                  v-for="sec in group.sections"
                  :key="sec.title"
                  class="mega-section"
                >
                  <div class="mega-sec-title">{{ sec.title }}</div>
                  <div class="mega-items" :class="{ 'items-2col': group.sections.length === 1 && group.cols === 2 }">
                    <button
                      v-for="item in sec.items"
                      :key="item.path"
                      type="button"
                      role="menuitem"
                      class="mega-item"
                      :class="{ active: route.path === item.path }"
                      @click="navigateTo(item.path)"
                    >
                      <span class="mega-item-icon" aria-hidden="true">{{ item.icon }}</span>
                      <span class="mega-item-body">
                        <span class="mega-item-head">
                          <span class="mega-item-label">{{ item.label }}</span>
                          <span
                            v-if="item.requiresAuth && !auth.authenticated"
                            class="mega-lock-tag"
                            title="需登入後檢視"
                          >
                            🔒 需登入
                          </span>
                          <span v-else-if="route.path === item.path" class="mega-cur-tag">目前</span>
                        </span>
                        <span class="mega-item-desc">{{ item.desc }}</span>
                      </span>
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </transition>
        </div>
      </nav>

      <div class="header-right">
        <div class="header-search">
          <SearchBox />
        </div>

        <el-dropdown v-if="auth.authenticated" trigger="click" @command="handleUserCmd">
          <el-button size="small" plain class="user-btn" :title="lineOff ? 'LINE 通知關著' : undefined">
            {{ lineOff ? '🔕' : '👤' }} {{ auth.displayLabel }} ▾
          </el-button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="portfolio">🩺 持股診斷</el-dropdown-item>
              <el-dropdown-item command="review">📊 交易復盤</el-dropdown-item>
              <el-dropdown-item v-if="auth.isAdmin" divided command="admin-users">🛡️ 帳號管理</el-dropdown-item>
              <el-dropdown-item v-if="auth.isAdmin" command="line">{{ lineOff ? '🔕 LINE 通知（已關閉）' : '🔔 LINE 通知' }}</el-dropdown-item>
              <el-dropdown-item :divided="!auth.isAdmin" command="password">🔑 修改密碼</el-dropdown-item>
              <el-dropdown-item command="logout">登出</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
        <el-button v-else size="small" type="primary" plain @click="goLogin">
          🔒 登入
        </el-button>
      </div>
    </el-header>

    <el-main class="app-main">
      <router-view :key="route.fullPath" />
    </el-main>

    <LineSwitch v-if="auth.isAdmin" v-model="lineDialogVisible" />

    <el-dialog v-model="pwDialogVisible" title="修改密碼" width="380px" destroy-on-close>
      <el-form label-position="top" @submit.prevent="submitPasswordChange">
        <el-form-item label="目前密碼">
          <el-input v-model="pwForm.current_password" type="password" show-password autocomplete="current-password" />
        </el-form-item>
        <el-form-item label="新密碼（至少 8 碼）">
          <el-input v-model="pwForm.new_password" type="password" show-password autocomplete="new-password" />
        </el-form-item>
        <el-form-item label="確認新密碼">
          <el-input v-model="pwForm.confirm_password" type="password" show-password autocomplete="new-password" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="pwDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="pwSubmitting" @click="submitPasswordChange">更新密碼</el-button>
      </template>
    </el-dialog>
  </el-container>
</template>

<style scoped>
.app-shell {
  height: 100vh;
}

.app-header {
  display: flex;
  align-items: center;
  gap: 14px;
  border-bottom: 1px solid var(--el-border-color-light);
  background: var(--el-bg-color);
  padding: 0 18px;
  height: 56px;
  position: relative;
  z-index: 100;
}

.brand-btn {
  appearance: none;
  border: 0;
  background: transparent;
  padding: 0;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  white-space: nowrap;
  color: var(--el-text-color-primary);
  flex-shrink: 0;
}

.brand-icon {
  font-size: 19px;
}

.brand-text {
  font-size: 17px;
  font-weight: 700;
  letter-spacing: -0.01em;
}

.top-nav {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 1;
  min-width: 0;
  height: 100%;
}

.nav-link {
  appearance: none;
  border: 0;
  border-bottom: 2px solid transparent;
  background: transparent;
  height: 100%;
  padding: 0 12px;
  font-size: 14px;
  font-weight: 500;
  color: var(--el-text-color-primary);
  cursor: pointer;
  white-space: nowrap;
  transition: color 0.15s ease, border-color 0.15s ease;
}

.nav-link:hover {
  color: var(--el-color-primary);
}

.nav-link.active {
  color: var(--el-color-primary);
  border-bottom-color: var(--el-color-primary);
  font-weight: 600;
}

.nav-divider {
  width: 1px;
  height: 18px;
  background: var(--el-border-color-light);
  margin: 0 4px;
  flex-shrink: 0;
}

.nav-group {
  position: relative;
  display: inline-flex;
  align-items: center;
  height: 100%;
}

.nav-trigger {
  appearance: none;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px 6px 12px;
  border-radius: 7px;
  border: 1px solid var(--el-border-color-light);
  background: var(--el-fill-color-extra-light);
  color: var(--el-text-color-primary);
  font-size: 13.5px;
  font-weight: 500;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.15s ease;
}

.nav-trigger:hover,
.nav-trigger.open {
  border-color: var(--el-color-primary-light-5);
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
}

.nav-trigger.active {
  border-color: var(--el-color-primary-light-3);
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
  font-weight: 600;
}

.group-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  background: var(--el-fill-color);
  color: var(--el-text-color-secondary);
  transition: all 0.15s ease;
}

.nav-trigger:hover .group-count,
.nav-trigger.open .group-count,
.nav-trigger.active .group-count {
  background: var(--el-color-primary-light-8);
  color: var(--el-color-primary);
}

.chevron {
  color: var(--el-text-color-secondary);
  transition: transform 0.18s ease, color 0.15s ease;
  flex-shrink: 0;
}

.nav-trigger:hover .chevron,
.nav-trigger.open .chevron,
.nav-trigger.active .chevron {
  color: var(--el-color-primary);
}

.chevron.rotated {
  transform: rotate(180deg);
}

/* Mega Menu 展開面板 */
.mega-panel {
  position: absolute;
  top: calc(100% - 4px);
  left: 0;
  width: min(var(--mega-width, 520px), calc(100vw - 24px));
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 10px;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.12), 0 2px 6px rgba(0, 0, 0, 0.06);
  padding: 12px;
  z-index: 2000;
}

.mega-panel.cols-3 {
  left: -180px;
}

.mega-panel.align-right {
  left: auto;
  right: 0;
}

.mega-grid {
  display: grid;
  gap: 12px;
}

.mega-grid.sections-3 {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.mega-grid.sections-1 {
  grid-template-columns: 1fr;
}

.mega-section {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.mega-sec-title {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--el-text-color-secondary);
  padding: 0 8px 4px;
  border-bottom: 1px solid var(--el-border-color-extra-light);
}

.mega-items {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.mega-items.items-2col {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
}

.mega-item {
  appearance: none;
  border: 1px solid transparent;
  background: transparent;
  border-radius: 8px;
  padding: 8px 10px;
  display: flex;
  align-items: flex-start;
  gap: 9px;
  text-align: left;
  cursor: pointer;
  width: 100%;
  transition: background 0.12s ease, border-color 0.12s ease;
}

.mega-item:hover {
  background: var(--el-fill-color-lighter);
  border-color: var(--el-border-color-lighter);
}

.mega-item.active {
  background: var(--el-color-primary-light-9);
  border-color: var(--el-color-primary-light-7);
}

.mega-item-icon {
  font-size: 16px;
  line-height: 1.3;
  flex-shrink: 0;
  margin-top: 1px;
}

.mega-item-body {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  flex: 1;
}

.mega-item-head {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.mega-item-label {
  font-size: 13.5px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.mega-item.active .mega-item-label {
  color: var(--el-color-primary);
}

.mega-item-desc {
  font-size: 11.5px;
  line-height: 1.4;
  color: var(--el-text-color-secondary);
}

.mega-lock-tag {
  font-size: 10.5px;
  padding: 0 5px;
  border-radius: 4px;
  background: var(--el-fill-color);
  color: var(--el-text-color-secondary);
  white-space: nowrap;
}

.mega-cur-tag {
  font-size: 10.5px;
  padding: 0 5px;
  border-radius: 4px;
  background: var(--el-color-primary);
  color: #fff;
  white-space: nowrap;
}

.mega-fade-enter-active,
.mega-fade-leave-active {
  transition: opacity 0.14s ease, transform 0.14s ease;
}

.mega-fade-enter-from,
.mega-fade-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}

.header-right {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

.header-search {
  flex-shrink: 0;
}

.user-btn {
  max-width: 150px;
  overflow: hidden;
  text-overflow: ellipsis;
}

.app-main {
  background: var(--el-fill-color-extra-light);
  padding: 16px 20px;
}

@media (max-width: 1080px) {
  .brand-text {
    display: none;
  }
  .mega-grid.sections-3 {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 820px) {
  .app-header {
    padding: 0 10px;
    gap: 6px;
  }
  .nav-link {
    padding: 0 8px;
    font-size: 13px;
  }
  .nav-trigger {
    padding: 5px 8px;
    font-size: 12.5px;
  }
  .mega-grid.sections-3,
  .mega-items.items-2col {
    grid-template-columns: 1fr;
  }
  .app-main {
    padding: 12px;
  }
}
</style>
