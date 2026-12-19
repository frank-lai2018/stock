<script setup>
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  getAdminUsers,
  adminCreateUser,
  adminResetPassword,
  adminSetUserActive,
  adminUpdateSettings,
} from '../api'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const users = ref([])
const allowRegister = ref(true)
const loading = ref(false)
const savingReg = ref(false)

// 重設密碼對話框
const resetDialog = ref(false)
const resetTarget = ref(null)
const resetPassword = ref('')
const resetBusy = ref(false)

// 新增帳號對話框
const createDialog = ref(false)
const createBusy = ref(false)
const createForm = ref({ username: '', display_name: '', password: '', role: 'user' })

function fmtTime(ts) {
  if (!ts) return '—'
  try {
    const d = new Date(ts)
    if (Number.isNaN(d.getTime())) return String(ts).slice(0, 19).replace('T', ' ')
    const p = (n) => String(n).padStart(2, '0')
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
  } catch {
    return String(ts)
  }
}

function generateTempPassword(len = 12) {
  const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%'
  const arr = new Uint32Array(len)
  if (typeof crypto !== 'undefined' && crypto.getRandomValues) {
    crypto.getRandomValues(arr)
  } else {
    for (let i = 0; i < len; i++) arr[i] = Math.floor(Math.random() * chars.length)
  }
  return Array.from(arr, (n) => chars[n % chars.length]).join('')
}

async function copyText(text) {
  if (!text) return
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已複製到剪貼簿')
  } catch {
    ElMessage.info('請手動複製密碼')
  }
}

async function load() {
  loading.value = true
  try {
    const res = await getAdminUsers()
    users.value = res.users || []
    allowRegister.value = Boolean(res.allow_register)
    auth.allowRegister = allowRegister.value
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '載入帳號列表失敗')
  } finally {
    loading.value = false
  }
}

async function onToggleRegister(val) {
  savingReg.value = true
  try {
    const res = await adminUpdateSettings({ allow_register: val })
    allowRegister.value = Boolean(res.allow_register)
    auth.allowRegister = allowRegister.value
    ElMessage.success(allowRegister.value ? '已開放新帳號註冊' : '已關閉公開註冊（管理員仍可於此頁手動建立帳號）')
  } catch (e) {
    allowRegister.value = !val
    ElMessage.error(e?.response?.data?.detail || '更新設定失敗')
  } finally {
    savingReg.value = false
  }
}

function openReset(row) {
  resetTarget.value = row
  resetPassword.value = generateTempPassword(12)
  resetDialog.value = true
}

async function submitReset() {
  if (!resetTarget.value) return
  if ((resetPassword.value || '').length < 8) {
    ElMessage.warning('新密碼至少需要 8 碼')
    return
  }
  resetBusy.value = true
  try {
    const res = await adminResetPassword(resetTarget.value.id, resetPassword.value)
    ElMessage.success(res.message || '密碼已重設')
    resetDialog.value = false
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '重設密碼失敗')
  } finally {
    resetBusy.value = false
  }
}

async function toggleActive(row) {
  const nextState = !row.is_active
  const verb = nextState ? '重新啟用' : '停用'
  try {
    await ElMessageBox.confirm(
      `確定要${verb}帳號「${row.username}」？${nextState ? '' : '停用後該帳號所有裝置將立即登出。'}`,
      `${verb}帳號`,
      { type: nextState ? 'info' : 'warning' },
    )
  } catch {
    return
  }
  try {
    await adminSetUserActive(row.id, nextState)
    ElMessage.success(`已${verb}帳號 ${row.username}`)
    await load()
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || `${verb}失敗`)
  }
}

function openCreate() {
  createForm.value = { username: '', display_name: '', password: generateTempPassword(12), role: 'user' }
  createDialog.value = true
}

async function submitCreate() {
  if (!createForm.value.username.trim()) {
    ElMessage.warning('請輸入帳號')
    return
  }
  if ((createForm.value.password || '').length < 8) {
    ElMessage.warning('密碼至少需要 8 碼')
    return
  }
  createBusy.value = true
  try {
    await adminCreateUser({
      username: createForm.value.username.trim(),
      display_name: createForm.value.display_name.trim() || undefined,
      password: createForm.value.password,
      role: createForm.value.role,
    })
    ElMessage.success(`已建立帳號 ${createForm.value.username.trim()}`)
    createDialog.value = false
    await load()
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '建立帳號失敗')
  } finally {
    createBusy.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="admin-page">
    <div class="header-card">
      <div class="header-left">
        <b class="title">🛡️ 帳號管理</b>
        <el-tag size="small" effect="plain">共 {{ users.length }} 位帳號</el-tag>
        <span class="muted small">管理員可重設遺忘密碼、停用帳號或開關公開註冊；各帳號交易帳彼此完全獨立。</span>
      </div>
      <div class="header-right">
        <div class="reg-switch">
          <span class="small">開放公開註冊</span>
          <el-switch
            v-model="allowRegister"
            :loading="savingReg"
            size="small"
            @change="onToggleRegister"
          />
        </div>
        <el-button type="primary" size="small" @click="openCreate">＋ 新增帳號</el-button>
        <el-button size="small" :loading="loading" @click="load">重新整理</el-button>
      </div>
    </div>

    <div class="table-card">
      <el-table :data="users" v-loading="loading" stripe size="small">
        <el-table-column prop="id" label="ID" width="66" align="center" />
        <el-table-column label="帳號" min-width="140">
          <template #default="{ row }">
            <b>{{ row.username }}</b>
            <el-tag v-if="row.id === auth.user?.id" size="small" type="primary" effect="plain" style="margin-left: 6px">我</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="display_name" label="顯示名稱" min-width="130" />
        <el-table-column label="角色" width="100" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.role === 'admin'" size="small" type="danger" effect="plain">管理員</el-tag>
            <el-tag v-else size="small" type="info" effect="plain">一般用戶</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="狀態" width="96" align="center">
          <template #default="{ row }">
            <el-tag :type="row.is_active ? 'success' : 'info'" size="small" effect="dark">
              {{ row.is_active ? '啟用中' : '已停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="最後登入" width="160">
          <template #default="{ row }"><span class="num">{{ fmtTime(row.last_login_at) }}</span></template>
        </el-table-column>
        <el-table-column label="建立時間" width="160">
          <template #default="{ row }"><span class="num">{{ fmtTime(row.created_at) }}</span></template>
        </el-table-column>
        <el-table-column label="操作" width="180" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openReset(row)">重設密碼</el-button>
            <el-tooltip
              :disabled="row.id !== auth.user?.id"
              content="不可停用目前登入中的管理員帳號"
              placement="top"
            >
              <span>
                <el-button
                  link
                  :type="row.is_active ? 'danger' : 'success'"
                  size="small"
                  :disabled="row.id === auth.user?.id"
                  @click="toggleActive(row)"
                >
                  {{ row.is_active ? '停用' : '啟用' }}
                </el-button>
              </span>
            </el-tooltip>
          </template>
        </el-table-column>
      </el-table>

      <div class="footnote">
        安全說明：重設密碼會立即作廢該帳號所有舊登入工作階段並解除登入失敗鎖定，對方使用新密碼登入後可由右上角「修改密碼」自行變更。
      </div>
    </div>

    <!-- 重設密碼對話框 -->
    <el-dialog v-model="resetDialog" :title="`重設密碼：${resetTarget?.username || ''}`" width="420px" destroy-on-close>
      <el-form label-position="top" @submit.prevent="submitReset">
        <el-form-item label="新密碼（至少 8 碼，已先幫你產生臨時密碼）">
          <div class="pw-row">
            <el-input v-model="resetPassword" placeholder="輸入新密碼" clearable />
            <el-button @click="resetPassword = generateTempPassword(12)">重產</el-button>
            <el-button type="primary" plain @click="copyText(resetPassword)">複製</el-button>
          </div>
        </el-form-item>
        <div class="muted small">
          提醒：請先按「複製」保存新密碼再送出；送出後系統只儲存雜湊值，無法再次查看明碼。
        </div>
      </el-form>
      <template #footer>
        <el-button @click="resetDialog = false">取消</el-button>
        <el-button type="primary" :loading="resetBusy" @click="submitReset">確認重設</el-button>
      </template>
    </el-dialog>

    <!-- 手動新增帳號對話框 -->
    <el-dialog v-model="createDialog" title="新增使用者帳號" width="420px" destroy-on-close>
      <el-form label-position="top" @submit.prevent="submitCreate">
        <el-form-item label="帳號">
          <el-input v-model="createForm.username" placeholder="3～32 碼英數字或 _ . -" clearable />
        </el-form-item>
        <el-form-item label="顯示名稱（選填）">
          <el-input v-model="createForm.display_name" placeholder="留空則顯示帳號" clearable />
        </el-form-item>
        <el-form-item label="初始密碼（至少 8 碼）">
          <div class="pw-row">
            <el-input v-model="createForm.password" placeholder="至少 8 碼" clearable />
            <el-button @click="createForm.password = generateTempPassword(12)">重產</el-button>
            <el-button type="primary" plain @click="copyText(createForm.password)">複製</el-button>
          </div>
        </el-form-item>
        <el-form-item label="角色">
          <el-radio-group v-model="createForm.role" size="small">
            <el-radio-button value="user">一般用戶</el-radio-button>
            <el-radio-button value="admin">管理員</el-radio-button>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createDialog = false">取消</el-button>
        <el-button type="primary" :loading="createBusy" @click="submitCreate">建立帳號</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.admin-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.header-card,
.table-card {
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 10px;
  padding: 14px 16px;
}

.header-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
}

.header-left,
.header-right {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}

.title {
  font-size: 16px;
}

.reg-switch {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border-radius: 6px;
  background: var(--el-fill-color-lighter);
  border: 1px solid var(--el-border-color-lighter);
}

.pw-row {
  display: flex;
  gap: 8px;
  width: 100%;
}

.num {
  font-variant-numeric: tabular-nums;
}

.muted {
  color: var(--el-text-color-secondary);
}

.small {
  font-size: 12px;
}

.footnote {
  margin-top: 10px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
</style>
