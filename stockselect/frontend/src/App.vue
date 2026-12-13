<script setup>
import { useRoute, useRouter } from 'vue-router'
import SearchBox from './components/SearchBox.vue'

const route = useRoute()
const router = useRouter()
</script>

<template>
  <el-container class="app-shell">
    <el-header class="app-header">
      <button type="button" class="brand-btn" @click="router.push('/')">
        <span class="brand-icon">📈</span>
        <span class="brand-text">台股選股系統</span>
      </button>

      <el-menu
        mode="horizontal"
        :router="true"
        :default-active="route.path"
        :ellipsis="false"
        class="app-menu"
      >
        <el-menu-item index="/">首頁</el-menu-item>
        <el-menu-item index="/daily-decision">今日決策中心</el-menu-item>

        <el-sub-menu index="group-market">
          <template #title>市場與題材</template>
          <el-menu-item index="/themes">族群熱度</el-menu-item>
          <el-menu-item index="/us-themes">美台題材</el-menu-item>
          <el-menu-item index="/active-etf">主動 ETF</el-menu-item>
          <el-menu-item v-if="router.hasRoute('lin-streams')" index="/lin-streams">強哥直播研究</el-menu-item>
        </el-sub-menu>

        <el-sub-menu index="group-screen">
          <template #title>選股與型態</template>
          <el-menu-item-group title="條件選股">
            <el-menu-item index="/screener">多因子選股器</el-menu-item>
            <el-menu-item index="/growth">財報成長</el-menu-item>
            <el-menu-item index="/patterns">型態選股</el-menu-item>
          </el-menu-item-group>
          <el-menu-item-group title="波段型態掃描">
            <el-menu-item index="/breakout">型態突破</el-menu-item>
            <el-menu-item index="/continuation">整理突破</el-menu-item>
            <el-menu-item index="/near-breakout">接近突破</el-menu-item>
            <el-menu-item index="/toppattern">頭部反轉</el-menu-item>
          </el-menu-item-group>
          <el-menu-item-group title="策略決策與回測">
            <el-menu-item index="/breakout-decision">突破決策</el-menu-item>
            <el-menu-item index="/price-action">裸 K 決策</el-menu-item>
            <el-menu-item index="/weekly-breakout">週線突破</el-menu-item>
            <el-menu-item index="/backtest">型態回測</el-menu-item>
          </el-menu-item-group>
        </el-sub-menu>

        <el-sub-menu index="group-trade">
          <template #title>自選與交易</template>
          <el-menu-item index="/watchlist">自選股</el-menu-item>
          <el-menu-item index="/portfolio">持股診斷</el-menu-item>
          <el-menu-item index="/review">交易復盤</el-menu-item>
          <el-menu-item index="/drill">看圖練習</el-menu-item>
        </el-sub-menu>
      </el-menu>

      <div class="header-search">
        <SearchBox />
      </div>
    </el-header>

    <el-main class="app-main">
      <router-view :key="route.fullPath" />
    </el-main>
  </el-container>
</template>

<style scoped>
.app-shell {
  height: 100vh;
}

.app-header {
  display: flex;
  align-items: center;
  gap: 16px;
  border-bottom: 1px solid var(--el-border-color-light);
  background: var(--el-bg-color);
  padding: 0 20px;
  height: 56px;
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
}

.brand-icon {
  font-size: 19px;
}

.brand-text {
  font-size: 17px;
  font-weight: 700;
  letter-spacing: -0.01em;
}

.app-menu {
  border-bottom: 0 !important;
  flex: 1;
  min-width: 0;
  height: 55px;
}

.app-menu :deep(.el-menu-item),
.app-menu :deep(.el-sub-menu__title) {
  height: 55px;
  line-height: 55px;
  padding: 0 14px;
  font-size: 14px;
}

.header-search {
  flex-shrink: 0;
}

.app-main {
  background: var(--el-fill-color-extra-light);
  padding: 16px 20px;
}

@media (max-width: 960px) {
  .app-header {
    padding: 0 10px;
    gap: 8px;
  }
  .brand-text {
    display: none;
  }
  .app-main {
    padding: 12px;
  }
}
</style>
