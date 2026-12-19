<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../stores/auth'
import { sanitizeRedirect } from '../utils/authGuard'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const mode = ref('login') // 'login' | 'register'
const submitting = ref(false)
const errorMsg = ref('')

const form = ref({
  username: '',
  display_name: '',
  password: '',
  confirm_password: '',
  remember: true,
})

const redirectTarget = computed(() => sanitizeRedirect(route.query.redirect, '/portfolio'))
const isFirstSetup = computed(() => auth.checked && !auth.hasUsers)
const canRegister = computed(() => isFirstSetup.value || auth.allowRegister)

watch(
  isFirstSetup,
  (first) => {
    if (first) mode.value = 'register'
  },
  { immediate: true },
)

onMounted(async () => {
  await auth.ensureChecked()
  if (auth.authenticated) {
    router.replace(redirectTarget.value)
  } else if (!auth.hasUsers) {
    mode.value = 'register'
  }
})

function switchMode(next) {
  mode.value = next
  errorMsg.value = ''
}

async function submit() {
  errorMsg.value = ''
  const username = form.value.username.trim()
  if (!username) {
    errorMsg.value = '請輸入帳號'
    return
  }
  if (!form.value.password) {
    errorMsg.value = '請輸入密碼'
    return
  }

  if (mode.value === 'register') {
    if (form.value.password.length < 8) {
      errorMsg.value = '密碼長度至少需要 8 碼'
      return
    }
    if (form.value.password !== form.value.confirm_password) {
      errorMsg.value = '兩次輸入的密碼不一致'
      return
    }
  }

  submitting.value = true
  try {
    if (mode.value === 'register') {
      const res = await auth.register({
        username,
        display_name: form.value.display_name.trim() || undefined,
        password: form.value.password,
        remember: form.value.remember,
      })
      if (res.claimed_trades > 0) {
        ElMessage.success(`已建立管理員帳號，並自動歸戶既有的 ${res.claimed_trades} 筆交易紀錄`)
      } else {
        ElMessage.success('註冊並登入成功')
      }
    } else {
      await auth.login({
        username,
        password: form.value.password,
        remember: form.value.remember,
      })
      ElMessage.success('登入成功')
    }
    router.replace(redirectTarget.value)
  } catch (e) {
    errorMsg.value = e?.response?.data?.detail || e.message || '驗證失敗，請稍後再試'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <div class="login-card">
      <div class="login-head">
        <div class="brand">🔒 個人帳戶驗證</div>
        <p class="subtitle">
          持股診斷、交易復盤、個股 K 線買賣點與策略履歷皆依個人帳號獨立隔離保存。
        </p>
      </div>

      <el-alert
        v-if="isFirstSetup"
        type="info"
        :closable="false"
        show-icon
        class="setup-alert"
        title="首次設定：建立第一位管理員帳號"
        description="系統尚未建立任何帳號。建立第一位帳號後會自動成為管理員，且資料庫既有的交易帳紀錄將自動歸戶到這個帳號。"
      />

      <div v-else class="mode-tabs" role="tablist">
        <button
          type="button"
          role="tab"
          class="mode-btn"
          :class="{ active: mode === 'login' }"
          :aria-selected="mode === 'login'"
          @click="switchMode('login')"
        >
          帳號登入
        </button>
        <button
          v-if="canRegister"
          type="button"
          role="tab"
          class="mode-btn"
          :class="{ active: mode === 'register' }"
          :aria-selected="mode === 'register'"
          @click="switchMode('register')"
        >
          註冊新帳號
        </button>
      </div>

      <el-alert
        v-if="errorMsg"
        type="error"
        :title="errorMsg"
        :closable="false"
        show-icon
        class="err-alert"
      />

      <el-form label-position="top" class="login-form" @submit.prevent="submit">
        <el-form-item label="帳號">
          <el-input
            v-model="form.username"
            placeholder="3～32 碼英數字或 _ . -"
            autocomplete="username"
            clearable
          />
        </el-form-item>

        <el-form-item v-if="mode === 'register'" label="顯示名稱（選填）">
          <el-input
            v-model="form.display_name"
            placeholder="例如：Frank（留空則顯示帳號）"
            clearable
          />
        </el-form-item>

        <el-form-item label="密碼">
          <el-input
            v-model="form.password"
            type="password"
            show-password
            :placeholder="mode === 'register' ? '至少 8 碼' : '請輸入密碼'"
            :autocomplete="mode === 'register' ? 'new-password' : 'current-password'"
            @keyup.enter="submit"
          />
        </el-form-item>

        <el-form-item v-if="mode === 'register'" label="確認密碼">
          <el-input
            v-model="form.confirm_password"
            type="password"
            show-password
            placeholder="再輸入一次密碼"
            autocomplete="new-password"
            @keyup.enter="submit"
          />
        </el-form-item>

        <div class="form-extra">
          <el-checkbox v-model="form.remember">保持登入 30 天（未勾選維持 7 天）</el-checkbox>
        </div>

        <el-button
          type="primary"
          size="large"
          class="submit-btn"
          :loading="submitting"
          native-type="submit"
        >
          {{ isFirstSetup ? '建立管理員帳號並登入' : mode === 'register' ? '建立帳號並登入' : '登入' }}
        </el-button>
      </el-form>

      <div class="login-foot">
        <span class="muted">行情瀏覽、選股器、族群熱度與公開訊號不需登入即可使用。</span>
        <el-button link type="primary" size="small" @click="router.push('/')">← 回首頁</el-button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.login-page {
  min-height: calc(100vh - 110px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px 12px;
}

.login-card {
  width: 100%;
  max-width: 420px;
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  border-radius: 12px;
  padding: 24px 26px;
  box-shadow: 0 6px 24px rgba(0, 0, 0, 0.05);
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.login-head {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.brand {
  font-size: 19px;
  font-weight: 700;
  color: var(--el-text-color-primary);
}

.subtitle {
  margin: 0;
  font-size: 13px;
  line-height: 1.55;
  color: var(--el-text-color-secondary);
}

.setup-alert,
.err-alert {
  margin: 0;
}

.mode-tabs {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
  gap: 6px;
  padding: 4px;
  border-radius: 8px;
  background: var(--el-fill-color-lighter);
}

.mode-btn {
  border: 0;
  border-radius: 6px;
  padding: 8px 12px;
  background: transparent;
  color: var(--el-text-color-regular);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s ease;
}

.mode-btn.active {
  background: var(--el-bg-color);
  color: var(--el-color-primary);
  font-weight: 600;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
}

.login-form :deep(.el-form-item) {
  margin-bottom: 14px;
}

.form-extra {
  margin: -2px 0 14px;
}

.submit-btn {
  width: 100%;
}

.login-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px solid var(--el-border-color-lighter);
  font-size: 12px;
}

.muted {
  color: var(--el-text-color-secondary);
}
</style>
