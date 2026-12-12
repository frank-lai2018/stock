<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getThemeOptions, getThemeRanking } from '../api'
import { COMMON_THEME_CODES, hotThemeShortcuts, themeName } from '../utils/decisionThemes'

const props = defineProps({ modelValue: { type: Array, default: () => [] }, asOf: { type: String, default: null } })
const emit = defineEmits(['update:modelValue'])
const options = ref([])
const ranking = ref(null)
const loading = ref(false)
const optionsFailed = ref(false)
const rankingFailed = ref(false)
let alive = true
const groups = computed(() => [
  { label: '市場題材', items: options.value.filter(t => t.layer === 3) },
  { label: '產業鏈節點', items: options.value.filter(t => t.layer === 2) },
])
const hot = computed(() => hotThemeShortcuts(options.value, ranking.value, props.asOf))
const common = computed(() => COMMON_THEME_CODES.map(code => options.value.find(t => t.code === code)).filter(Boolean))
const returns = value => value == null || !Number.isFinite(Number(value)) ? '—' : `${(Number(value) * 100).toFixed(2)}%`
const tooltip = theme => `相對熱度 ${Number(theme.heat_score).toFixed(2)}｜5日 ${returns(theme.ret_5d)}｜20日 ${returns(theme.ret_20d)}｜站上月線 ${returns(theme.breadth_ma20)}`

function toggle(code) {
  if (!props.modelValue.includes(code) && props.modelValue.length >= 30) return ElMessage.warning('一次最多選擇 30 個族群')
  emit('update:modelValue', props.modelValue.includes(code)
    ? props.modelValue.filter(value => value !== code) : [...props.modelValue, code])
}

async function refresh() {
  if (loading.value) return
  loading.value = true
  try {
    const [available, ranked] = await Promise.allSettled([getThemeOptions({ timeout: 15000 }), getThemeRanking(3, 8, { timeout: 15000 })])
    if (!alive) return
    optionsFailed.value = available.status !== 'fulfilled' || !Array.isArray(available.value)
    rankingFailed.value = ranked.status !== 'fulfilled' || !Array.isArray(ranked.value?.rows)
    if (!optionsFailed.value) options.value = available.value
    if (!rankingFailed.value) ranking.value = ranked.value
    // 更新清單不改使用者已勾選的族群，避免自動放寬或切換選股範圍。
  } finally { if (alive) loading.value = false }
}

onMounted(refresh)
onBeforeUnmount(() => { alive = false })
</script>

<template>
  <section class="theme-filter" aria-label="熱門族群篩選">
    <div class="theme-controls">
      <label for="decision-theme-select">熱門族群</label>
      <el-select id="decision-theme-select" :model-value="modelValue" class="theme-select"
                 multiple filterable clearable collapse-tags collapse-tags-tooltip :max-collapse-tags="3"
                 :multiple-limit="30" :loading="loading" aria-label="熱門族群（可複選）"
                 placeholder="全部族群，可複選低軌衛星、AI 軟體等" @update:model-value="emit('update:modelValue', $event)">
        <el-option-group v-for="group in groups" :key="group.label" :label="group.label">
          <el-option v-for="t in group.items" :key="t.code" :label="`${themeName(t)}（${t.n} 檔）`" :value="t.code" />
        </el-option-group>
      </el-select>
      <el-button size="small" :loading="loading" @click="refresh">更新族群</el-button>
    </div>
    <div class="theme-shortcuts" aria-label="近期熱度排行">
      <span class="shortcut-label">近期熱度</span>
      <el-tag v-if="hot.asOf" size="small" type="info" effect="plain">資料日 {{ hot.asOf }}</el-tag>
      <el-tooltip v-for="t in hot.items" :key="t.code" :content="tooltip(t)" placement="top">
        <el-button size="small" :type="modelValue.includes(t.code) ? 'primary' : ''" :plain="!modelValue.includes(t.code)"
                   :aria-pressed="modelValue.includes(t.code)" @click="toggle(t.code)">#{{ t.heat_rank }} {{ themeName(t) }}</el-button>
      </el-tooltip>
      <span v-if="loading && !hot.items.length" class="hint">載入熱度中…</span>
      <span v-else-if="hot.status === 'stale'" class="hint">熱度日期與行情 {{ asOf }} 不一致，請更新族群並重新計算今日決策。</span>
      <span v-else-if="!hot.items.length" class="hint">暫無可用排行，可先使用常用題材或下拉清單。</span>
    </div>
    <div v-if="optionsFailed || rankingFailed" class="load-error" role="status">
      <span v-if="optionsFailed">族群清單更新失敗，保留上次選項。</span>
      <span v-if="rankingFailed">熱度更新失敗，保留上次取得的排行與資料日期。</span>
      可按「更新族群」重試。
    </div>
    <div class="theme-shortcuts" aria-label="常用題材">
      <span class="shortcut-label">常用題材</span>
      <el-button size="small" :type="!modelValue.length ? 'primary' : ''" :plain="!!modelValue.length"
                 @click="emit('update:modelValue', [])">全部族群</el-button>
      <el-button v-for="t in common" :key="t.code" size="small" :type="modelValue.includes(t.code) ? 'primary' : ''"
                 :plain="!modelValue.includes(t.code)" :aria-pressed="modelValue.includes(t.code)" @click="toggle(t.code)">{{ themeName(t) }}</el-button>
    </div>
    <div class="hint">近期熱度依資料庫最新市場題材排行前 8 名，每次開頁或更新族群時讀取；為相對排名，並非全部成分都上漲。可複選，符合任一族群即列入，買點沿用上方條件，既有持股仍納入全帳戶風險。</div>
  </section>
</template>

<style scoped>
.theme-filter { border-top: 1px solid #ebeef5; margin-top: 14px; padding-top: 12px; }
.theme-controls, .theme-shortcuts { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.theme-controls label, .shortcut-label { color: #606266; font-size: 13px; font-weight: 600; }
.theme-select { width: 560px; max-width: 100%; }
.theme-shortcuts { margin: 10px 0 8px; }
.theme-shortcuts :deep(.el-button + .el-button) { margin-left: 0; }
.hint, .load-error { font-size: 12px; line-height: 1.7; color: #909399; }
.load-error { color: #a96d13; }
</style>
