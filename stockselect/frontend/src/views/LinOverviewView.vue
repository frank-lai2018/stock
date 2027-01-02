<script setup>
import { ref } from 'vue'

const HOME = '/api/lin-screener/reports/overview.html'
const visit = ref(0)      // 換 key 重新載入，從各輪報告回到總整理
</script>

<template>
  <main class="lin-overview">
    <header>
      <div><h1>強哥研究總整理</h1><p>每週怎麼做、兩套名單的成績、測過沒用的清單。點輪次可以看那一輪的報告。</p></div>
      <span><el-button @click="visit++">回到總整理</el-button><a :href="HOME" target="_blank" rel="noopener">另開視窗</a></span>
    </header>
    <iframe :key="visit" :src="HOME" title="強哥研究總整理" sandbox="allow-scripts allow-popups allow-downloads" />
  </main>
</template>

<style scoped>
.lin-overview { display: flex; flex-direction: column; height: calc(100vh - 130px); min-height: 480px; }
header { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px 16px; margin-bottom: 12px; }
h1 { margin: 0; font-size: 22px; }
p { margin: 4px 0 0; color: #606266; }
header a { margin-left: 12px; }
iframe { flex: 1; width: 100%; border: 1px solid #dcdfe6; border-radius: 6px; background: #fff; }
</style>
