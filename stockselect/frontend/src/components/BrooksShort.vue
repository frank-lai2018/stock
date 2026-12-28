<script setup>
import { computed, ref } from 'vue'
import { number, shortAction, shortState, shortTrades, signed, tone } from '../utils/brooksPlan'

const props = defineProps({ short: { type: Object, required: true } })

const market = computed(() => props.short.market)
const which = ref('open')
const rows = computed(() => shortTrades(props.short.trades, which.value))
const share = (v) => v == null ? '—' : number(v, 1, true) + '%'
</script>

<template>
  <div>
    <el-alert v-if="short.warning" :title="short.warning" type="warning" :closable="false" />

    <section class="verdict" :class="market.allowed ? 'yes' : 'wait'">
      <h2>{{ market.allowed ? '大盤允許，可以買' : '大盤不允許，現在不能買' }}</h2>
      <p>{{ market.reason }}{{ market.next }}</p>
      <p class="note">這裡看的是上個月底的結果，月底收盤後才更新，所以月中可能和「每月一籃」不同。</p>
      <p class="small"><b>怎麼買</b>　名單前 5 檔，隔天開盤買，每檔一成資金，最多 10 檔</p>
      <p class="small"><b>怎麼賣</b>　盤中漲到買價的 1.088 倍就賣，扣成本淨賺 8%。抱滿 40 個交易日還沒到，下一個交易日開盤賣。不停損</p>
      <p class="small"><b>過去成績</b>　2016 年以後單筆勝率 71.9%、每筆 +1.8%；2005–2010 年 75.1%、+3.4%</p>
      <p class="small"><b>注意</b>　這是短線參考，還不是正式策略。2016 年以後帳戶最多回落 43%，比加權指數的 32% 深，請用小部位</p>
    </section>

    <section>
      <h2>{{ short.as_of }} 收盤後的名單</h2>
      <el-alert v-if="short.list.length && !market.allowed" title="現在不能買，這份名單只供對照。" type="warning" :closable="false" />
      <p v-if="short.note" class="meta">{{ short.note }}</p>
      <el-table :data="short.list" stripe empty-text="這一天沒有名單。" style="width: 100%">
        <el-table-column label="名次" prop="rank" width="70" />
        <el-table-column label="股票" min-width="140"><template #default="{ row }"><router-link :to="'/stock/' + row.id">{{ row.id }} {{ row.name }}</router-link></template></el-table-column>
        <el-table-column label="明天怎麼做" min-width="185"><template #default="{ row }"><b v-if="row.buy && !row.held && market.allowed">{{ shortAction(row, true) }}</b><span v-else class="quiet">{{ shortAction(row, market.allowed) }}</span></template></el-table-column>
        <el-table-column label="收盤" min-width="90" align="right"><template #default="{ row }">{{ number(row.close) }}</template></el-table-column>
        <el-table-column label="離一年高點" min-width="110" align="right"><template #default="{ row }">{{ signed(row.near) }}</template></el-table-column>
        <el-table-column label="投信 5 日買超" min-width="125" align="right"><template #default="{ row }">{{ signed(row.trust) }}</template></el-table-column>
        <el-table-column label="營收加速" min-width="100" align="right"><template #default="{ row }">{{ signed(row.growth, 0, '') }}</template></el-table-column>
        <el-table-column label="最近一季 EPS" min-width="125" align="right"><template #default="{ row }">{{ number(row.eps, 2, true) }}</template></el-table-column>
      </el-table>
      <p v-if="short.list.length" class="meta">從 {{ number(short.eligible, 0) }} 檔最近一季有賺錢的電子股中，把離一年高點、投信買超、營收加速三項名次相加，取最高的 10 檔。投信 5 日買超是占平常 5 日成交量的比例；營收加速是近 3 個月年增率減去近 12 個月年增率，單位為百分點。</p>
    </section>

    <section>
      <h2>實際紀錄</h2>
      <p v-if="!short.days" class="empty">還沒有紀錄。第一份名單會在 {{ short.first }} 晚上更新後自動存下來，存過就不再更改。</p>
      <template v-else>
        <p>從 {{ short.first }} 起已存 {{ short.days }} 天名單，存過不再更改。下面假設每一檔都照規則買賣，報酬已扣成本。</p>
        <el-table :data="short.groups" style="width: 100%">
          <el-table-column label="名單當天" min-width="110"><template #default="{ row }">{{ row.allowed ? '可以買' : '不能買，只對照' }}</template></el-table-column>
          <el-table-column label="已滿 40 日" align="center">
            <el-table-column label="筆數" min-width="75" align="right"><template #default="{ row }">{{ row.count }}</template></el-table-column>
            <el-table-column label="勝率" min-width="85" align="right"><template #default="{ row }">{{ share(row.win) }}</template></el-table-column>
            <el-table-column label="每筆平均" min-width="95" align="right"><template #default="{ row }"><b :class="tone(row.net)">{{ signed(row.net) }}</b></template></el-table-column>
            <el-table-column label="同一天全部電子股" min-width="150" align="right"><template #default="{ row }">{{ row.count ? share(row.all_win) + '、' + signed(row.all_net) : '—' }}</template></el-table-column>
          </el-table-column>
          <el-table-column label="還沒滿 40 日" align="center">
            <el-table-column label="筆數" min-width="75" align="right"><template #default="{ row }">{{ row.rest }}</template></el-table-column>
            <el-table-column label="已停利" min-width="80" align="right"><template #default="{ row }">{{ row.rest_won }}</template></el-table-column>
            <el-table-column label="目前平均" min-width="95" align="right"><template #default="{ row }"><b :class="tone(row.rest_net)">{{ signed(row.rest_net) }}</b></template></el-table-column>
            <el-table-column label="同一天全部電子股" min-width="150" align="right"><template #default="{ row }">{{ signed(row.rest_all_net) }}</template></el-table-column>
          </el-table-column>
        </el-table>
        <p class="meta">滿 40 個交易日的才計入勝率。先賣掉的多半是賺的，太早計算會把勝率算高。</p>

        <div class="toolbar">
          <el-radio-group v-model="which">
            <el-radio-button value="open">還抱著</el-radio-button>
            <el-radio-button value="closed">已賣出</el-radio-button>
            <el-radio-button value="all">全部</el-radio-button>
          </el-radio-group>
          <span class="meta">{{ rows.length }} 筆</span>
        </div>
        <el-table :data="rows" :row-key="(r) => r.signal + r.id + r.allowed" stripe max-height="560" empty-text="目前沒有。" style="width: 100%">
          <el-table-column label="名單日" min-width="110"><template #default="{ row }">{{ row.signal }}<small v-if="!row.allowed">只對照</small></template></el-table-column>
          <el-table-column label="股票" min-width="140"><template #default="{ row }"><router-link :to="'/stock/' + row.id">{{ row.id }} {{ row.name }}</router-link></template></el-table-column>
          <el-table-column label="狀態" min-width="150"><template #default="{ row }">{{ shortState(row) }}</template></el-table-column>
          <el-table-column label="買價" min-width="105" align="right"><template #default="{ row }">{{ number(row.price) }}<small v-if="row.bought">{{ row.bought }}</small></template></el-table-column>
          <el-table-column label="報酬" min-width="90" align="right"><template #default="{ row }"><b :class="tone(row.net)">{{ signed(row.net) }}</b></template></el-table-column>
          <el-table-column v-if="which !== 'closed'" key="goal" label="停利價" min-width="95" align="right"><template #default="{ row }">{{ number(row.goal) }}</template></el-table-column>
          <el-table-column v-if="which !== 'open'" key="sold" label="賣出日" min-width="110" align="right"><template #default="{ row }">{{ row.sold || '—' }}</template></el-table-column>
          <el-table-column key="all" label="同一天全部電子股" min-width="140" align="right"><template #default="{ row }"><span :class="tone(row.all_net)">{{ signed(row.all_net) }}</span></template></el-table-column>
        </el-table>
      </template>
    </section>

    <section>
      <h2>規則</h2>
      <ul>
        <li><b>股票範圍</b>　上市櫃電子股，近 20 日每天都有成交、平均成交額 2,000 萬元以上、股價 10 元以上、最近一季有賺錢。</li>
        <li><b>能不能買</b>　加權指數月收盤已連續 20 個月以上在 20 個月均線之上，或連續 15 個月以上的走勢結束還沒滿 10 個月，就不買。</li>
        <li><b>大跌時擋不住</b>　2026 年 9 月 21 日以後的 60 筆平均賠 7.5%。賺的每筆約 +8%，賠的平均 −11% 至 −14%；測過停損，結果更差。</li>
        <li><b>什麼時候檢查</b>　「可以買」的紀錄滿 100 筆時第一次檢查。勝率低於 60%、平均賠錢，或沒有贏過同一天全部電子股，就不再推薦。</li>
        <li>紀錄只存在執行每晚更新的這台電腦。完整說明在專案的 <code>ai_brook/brooks_research/goal80/beyond_k.md</code>。</li>
      </ul>
    </section>
  </div>
</template>

<style scoped src="./brooks.css"></style>
