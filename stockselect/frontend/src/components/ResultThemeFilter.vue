<script setup>
import { computed, onMounted, ref } from 'vue'
import { getThemeOptions } from '../api'
import { filterItemsByThemes, loadThemeOptionsCached, summarizeResultThemes } from '../utils/resultThemes'

const props = defineProps({
  items: { type: Array, default: () => [] },
  modelValue: { type: Array, default: () => [] },
  filteredCount: { type: Number, default: null },
  maxChips: { type: Number, default: 12 },
})
const emit = defineEmits(['update:modelValue'])

const options = ref([])
const loading = ref(false)

async function ensureOptions() {
  loading.value = true
  try {
    options.value = await loadThemeOptionsCached(() => getThemeOptions({ timeout: 15000 }))
  } finally {
    loading.value = false
  }
}

onMounted(ensureOptions)

const summary = computed(() =>
  summarizeResultThemes(props.items, options.value, props.modelValue, props.maxChips),
)

const matchedCount = computed(() =>
  props.filteredCount != null
    ? props.filteredCount
    : filterItemsByThemes(props.items, props.modelValue).length,
)

function toggle(code) {
  const cur = props.modelValue || []
  const next = cur.includes(code) ? cur.filter((c) => c !== code) : [...cur, code]
  emit('update:modelValue', next)
}

function clear() {
  if (props.modelValue?.length) emit('update:modelValue', [])
}

function optionLabel(t) {
  const hit = t.hitCount > 0 ? `命中 ${t.hitCount}` : '0'
  const total = t.n != null ? ` / ${t.n}檔` : ''
  return `${t.name}（${hit}${total}）`
}
</script>

<template>
  <section class="result-theme-bar" aria-label="搜尋結果族群過濾器">
    <div class="bar-main">
      <span class="bar-label">🔥 族群過濾</span>
      <el-button
        size="small"
        :type="!modelValue.length ? 'primary' : ''"
        :plain="!!modelValue.length"
        @click="clear"
      >
        全部 ({{ items.length }})
      </el-button>

      <el-tooltip
        v-for="chip in summary.chips"
        :key="chip.code"
        :content="`${chip.fullName}｜本次結果命中 ${chip.count} 檔`"
        placement="top"
      >
        <el-button
          size="small"
          :type="chip.selected ? 'primary' : ''"
          :plain="!chip.selected"
          :class="{ 'zero-hit': chip.count === 0 && !chip.selected }"
          @click="toggle(chip.code)"
        >
          {{ chip.name }} ({{ chip.count }})
        </el-button>
      </el-tooltip>

      <el-select
        :model-value="modelValue"
        multiple
        filterable
        clearable
        collapse-tags
        collapse-tags-tooltip
        :max-collapse-tags="2"
        size="small"
        :loading="loading"
        class="theme-picker"
        placeholder="搜尋更多題材／產業鏈（CPO、記憶體、低軌衛星…）"
        @update:model-value="emit('update:modelValue', $event)"
      >
        <el-option-group v-for="g in summary.groups" :key="g.label" :label="g.label">
          <el-option
            v-for="t in g.items"
            :key="t.code"
            :label="optionLabel(t)"
            :value="t.code"
          >
            <span class="opt-row">
              <span>{{ t.name }}</span>
              <span :class="t.hitCount > 0 ? 'opt-hit' : 'opt-zero'">
                {{ t.hitCount > 0 ? `命中 ${t.hitCount}` : '0' }}<template v-if="t.n != null"> / {{ t.n }}</template>
              </span>
            </span>
          </el-option>
        </el-option-group>
      </el-select>

      <template v-if="modelValue.length">
        <el-tag size="small" type="danger" effect="plain">
          族群篩出 {{ matchedCount }} / {{ items.length }} 檔
        </el-tag>
        <el-button link type="primary" size="small" @click="clear">清除族群</el-button>
      </template>
    </div>
  </section>
</template>

<style scoped>
.result-theme-bar {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 8px 12px;
  margin-bottom: 10px;
}
.bar-main {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
.bar-main :deep(.el-button + .el-button) {
  margin-left: 0;
}
.bar-label {
  font-size: 12px;
  font-weight: 700;
  color: #475569;
  margin-right: 2px;
  white-space: nowrap;
}
.zero-hit {
  opacity: 0.6;
}
.theme-picker {
  width: 285px;
  max-width: 100%;
}
.opt-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  width: 100%;
}
.opt-hit {
  color: #ea4c4c;
  font-weight: 600;
  font-size: 12px;
}
.opt-zero {
  color: #94a3b8;
  font-size: 12px;
}
</style>
