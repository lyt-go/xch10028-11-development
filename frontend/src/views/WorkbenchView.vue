<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">登记{{ meta.entity }}</button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">导出{{ meta.name }}清单</button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <!-- 探方布局图 (trench_layout) -->
    <section v-if="meta.key === 'trench_layout' && trenchGrid" class="viz-section">
      <h3>探方布局平面图</h3>
      <div class="trench-grid">
        <div v-for="cell in trenchGrid" :key="cell.id" class="trench-cell" :class="'status-' + cell.status" :title="`${cell.code}: ${cell.coord} (${cell.size}) - ${cell.strata_count}层`">
          <span class="cell-code">{{ cell.code }}</span>
          <span class="cell-strata">{{ cell.strata_count }}层</span>
        </div>
        <div v-if="!trenchGrid.length" class="empty-state">暂无探方布设数据</div>
      </div>
    </section>

    <!-- 地层柱状图 (stratum_record) -->
    <section v-if="meta.key === 'stratum_record' && stratumProfile.length" class="viz-section">
      <h3>地层柱状图</h3>
      <div class="stratum-column">
        <div v-for="(layer, idx) in stratumProfile" :key="layer.id" class="stratum-layer" :style="{ height: layer.thickness ? layer.thickness.replace(/[^0-9.]/g,'') * 3 + 'px' : '60px', order: idx }" :title="`${layer.code}: ${layer.description}`">
          <div class="layer-header">
            <strong>{{ layer.code }}</strong>
            <span class="layer-thickness">{{ layer.thickness }}</span>
          </div>
          <div class="layer-detail">
            <span class="layer-soil">{{ layer.soil_color }}</span>
            <span class="layer-items">遗物{{ layer.artifact_count }} | 土样{{ layer.sample_count }}</span>
          </div>
          <div class="layer-status" :class="layer.status">{{ layer.status }}</div>
        </div>
      </div>
    </section>

    <!-- 文物修复进度 (restoration_record) -->
    <section v-if="meta.key === 'restoration_record' && restorationData" class="viz-section">
      <h3>文物修复进度看板</h3>
      <div class="restoration-dashboard">
        <div class="resto-stats">
          <div class="resto-stat"><span>待修复</span><strong>{{ restorationData.pending }}</strong></div>
          <div class="resto-stat"><span>修复中</span><strong class="in-progress">{{ restorationData.in_progress }}</strong></div>
          <div class="resto-stat"><span>已完成</span><strong class="completed">{{ restorationData.completed }}</strong></div>
          <div class="resto-stat"><span>需重做</span><strong class="redo">{{ restorationData.redo }}</strong></div>
          <div class="resto-stat"><span>环境异常</span><strong class="alert">{{ restorationData.env_issues }}</strong></div>
        </div>
        <div class="progress-bar-wrap">
          <div class="progress-bar">
            <div class="progress-fill" :style="{ width: restorationData.completion_rate + '%' }"></div>
          </div>
          <span class="progress-label">完成率 {{ restorationData.completion_rate }}%</span>
        </div>
        <div class="resto-list" v-if="restorationData.items">
          <div v-for="item in restorationData.items" :key="item.id" class="resto-item" :class="'s-' + item.status">
            <span class="ri-object">{{ item.object }}</span>
            <span class="ri-type" v-if="item.artifact_type">{{ item.artifact_type }}</span>
            <span class="ri-method">{{ item.method }}</span>
            <span class="ri-status">{{ item.status }}</span>
          </div>
        </div>
      </div>
    </section>

    <!-- 预展照片通行回执核对 (audience_sharing / preview_pass) -->
    <section v-if="meta.key === 'audience_sharing' || meta.key === 'preview_pass'" class="viz-section">
      <h3>预展照片通行回执</h3>
      <form class="filter-bar" @submit.prevent="checkDelivery">
        <label class="filter-item">
          <span>通知编号</span>
          <input v-model="previewQuery.notificationNo" data-testid="preview-notification" placeholder="如 OUT-391" />
        </label>
        <label class="filter-item">
          <span>领取人</span>
          <input v-model="previewQuery.recipient" data-testid="preview-recipient" placeholder="讲解员姓名" />
        </label>
        <label v-if="meta.key === 'audience_sharing'" class="filter-item">
          <span>共享权限 ID</span>
          <input v-model="previewQuery.sharingId" data-testid="preview-sharing-id" placeholder="如 1" />
        </label>
        <label v-if="meta.key === 'preview_pass'" class="filter-item">
          <span>回执编号</span>
          <input v-model="previewQuery.passNo" data-testid="preview-pass-no" placeholder="如 PASS-OUT-391-1" />
        </label>
        <button class="btn" data-testid="preview-check" type="submit">核对可领取内容</button>
        <button v-if="meta.key === 'audience_sharing'" class="btn primary" data-testid="preview-deliver" type="button" @click="claimPreview">领取预展预览号</button>
      </form>
      <div v-if="previewResult" class="preview-result" data-testid="preview-result">
        <pre>{{ previewResult }}</pre>
      </div>
    </section>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">{{ item.status }}：{{ item.count }}</span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button v-for="action in meta.actions" :key="action" class="link" type="button" :data-testid="`action-${row.id}-${action}`" @click="runAction(action, row)">{{ action }}</button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2" class="empty-state">暂无{{ meta.name }}数据，可先登记{{ meta.entity }}</td>
        </tr>
      </tbody>
    </table></div>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="meta.fields.slice(0, 3).includes(field)" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">{{ creating ? '提交中…' : '确认登记' }}</button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import {
  createEntry,
  deliverPreview,
  downloadEntries,
  fetchDeliveryStatus,
  fetchPreviewPass,
  fetchRestorationProgress,
  fetchSharingCapabilities,
  fetchStratumProfile,
  fetchTrenchGrid,
  listEntries,
  moduleMeta,
  runAction as applyAction,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})

// Visualization state
const trenchGrid = ref<any[]>([])
const stratumProfile = ref<any[]>([])
const restorationData = ref<any>()

const stats = computed(() => {
  // 指标名里含某个状态名时按该状态计数；否则首位指标取记录总数。
  const countFor = (label: string, index: number) => {
    if (index === 0) return total.value
    const matched = meta.statuses.find((status) => label.includes(status))
    const fallback = matched ?? meta.statuses[index] ?? meta.statuses[meta.statuses.length - 1]
    return rows.value.filter((row) => row.status === fallback).length
  }
  return meta.metrics.map((label, index) => ({ label, value: countFor(label, index) }))
})

// 预展照片通行回执核对
const previewQuery = ref({ notificationNo: '', recipient: '', sharingId: '', passNo: '' })
const previewResult = ref('')

async function checkDelivery() {
  errorMessage.value = ''
  previewResult.value = ''
  try {
    if (meta.key === 'preview_pass') {
      previewResult.value = JSON.stringify(
        await fetchPreviewPass(previewQuery.value.passNo || previewQuery.value.notificationNo), null, 2)
      return
    }
    const sharingId = Number(previewQuery.value.sharingId)
    if (!sharingId) throw new Error('请填写共享权限 ID')
    const result = await fetchDeliveryStatus(
      sharingId, previewQuery.value.notificationNo, previewQuery.value.recipient)
    const caps = await fetchSharingCapabilities(sharingId)
    previewResult.value = JSON.stringify({ 领取人核对: result, 编辑权限: caps }, null, 2)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '核对失败'
  }
}

async function claimPreview() {
  errorMessage.value = ''
  previewResult.value = ''
  try {
    const result = await deliverPreview({
      通知编号: previewQuery.value.notificationNo,
      讲解员: previewQuery.value.recipient,
    })
    previewResult.value = JSON.stringify(result, null, 2)
    if (!result.ok) throw new Error(String(result.message || '领取失败'))
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '领取失败'
  }
}
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({ status, count: rows.value.filter((row) => String(row.status) === status).length })),
)

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try { await downloadEntries(meta.key, filters.value) }
  catch (error) { errorMessage.value = error instanceof Error ? error.message : '导出失败' }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
    loadVizData()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally { creating.value = false }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    await reload()
    loadVizData()
  } catch (error) { errorMessage.value = error instanceof Error ? error.message : '操作失败' }
}

let requestNumber = 0
async function reload() {
  const current = ++requestNumber
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    if (current !== requestNumber) return
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    if (current === requestNumber) errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

async function loadVizData() {
  try {
    if (meta.key === 'trench_layout') {
      const d = await fetchTrenchGrid()
      trenchGrid.value = d.grid || []
    }
    if (meta.key === 'stratum_record') {
      const d = await fetchStratumProfile()
      stratumProfile.value = d.profile || []
    }
    if (meta.key === 'restoration_record') {
      restorationData.value = await fetchRestorationProgress()
    }
  } catch { /* silently ignore viz load failures */ }
}

watch(() => props.moduleKey, () => {
  trenchGrid.value = []
  stratumProfile.value = []
  restorationData.value = undefined
  void reload()
  void loadVizData()
})

onMounted(() => {
  void reload()
  void loadVizData()
})
</script>

<style scoped>
.viz-section { margin: 16px 0; padding: 16px; background: #f8f9fa; border-radius: 8px; border: 1px solid #e0e0e0; }
.viz-section h3 { margin: 0 0 12px; font-size: 15px; color: #333; }

/* Trench Grid */
.trench-grid { display: flex; flex-wrap: wrap; gap: 8px; min-height: 60px; }
.trench-cell { width: 100px; height: 80px; border-radius: 6px; display: flex; flex-direction: column; align-items: center; justify-content: center; font-size: 11px; cursor: default; transition: transform 0.15s; border: 2px solid transparent; }
.trench-cell:hover { transform: scale(1.05); }
.cell-code { font-weight: 700; font-size: 12px; }
.cell-strata { font-size: 10px; margin-top: 4px; color: #666; }
.status-待布设 { background: #fce4ec; border-color: #f48fb1; }
.status-已布设 { background: #e8f5e9; border-color: #a5d6a7; }
.status-发掘中 { background: #fff3e0; border-color: #ffcc80; }
.status-已发掘 { background: #e3f2fd; border-color: #90caf9; }

/* Stratum Column */
.stratum-column { display: flex; flex-direction: column-reverse; gap: 2px; min-width: 300px; }
.stratum-layer { padding: 6px 10px; border-radius: 4px; border-left: 4px solid #8d6e63; background: linear-gradient(to right, #efebe9, #fff); min-height: 50px; display: flex; flex-direction: column; gap: 2px; }
.stratum-layer:nth-child(odd) { background: linear-gradient(to right, #d7ccc8, #fff); }
.layer-header { display: flex; justify-content: space-between; align-items: center; }
.layer-header strong { font-size: 13px; color: #4e342e; }
.layer-thickness { font-size: 11px; color: #8d6e63; }
.layer-detail { display: flex; gap: 12px; font-size: 10px; color: #666; }
.layer-status { font-size: 10px; color: #1976d2; }
.已记录 { color: #388e3c !important; }
.已复核 { color: #1565c0 !important; }
.需补充 { color: #e65100 !important; }

/* Restoration Dashboard */
.restoration-dashboard { display: flex; flex-direction: column; gap: 12px; }
.resto-stats { display: flex; gap: 12px; flex-wrap: wrap; }
.resto-stat { padding: 8px 14px; background: #fff; border-radius: 6px; border: 1px solid #ddd; display: flex; flex-direction: column; align-items: center; min-width: 80px; }
.resto-stat span { font-size: 11px; color: #888; }
.resto-stat strong { font-size: 20px; color: #333; margin-top: 2px; }
.resto-stat strong.in-progress { color: #ff9800; }
.resto-stat strong.completed { color: #4caf50; }
.resto-stat strong.redo { color: #f44336; }
.resto-stat strong.alert { color: #e91e63; }
.progress-bar-wrap { display: flex; align-items: center; gap: 10px; }
.progress-bar { flex: 1; background: #e0e0e0; border-radius: 10px; height: 16px; overflow: hidden; }
.progress-fill { height: 100%; background: linear-gradient(90deg, #66bb6a, #43a047); border-radius: 10px; transition: width 0.4s ease; }
.progress-label { font-size: 12px; color: #666; white-space: nowrap; }
.resto-list { display: flex; flex-direction: column; gap: 4px; max-height: 200px; overflow-y: auto; }
.resto-item { display: flex; gap: 10px; padding: 4px 8px; font-size: 12px; border-radius: 4px; align-items: center; }
.s-修复中 { background: #fff8e1; }
.s-已修复 { background: #e8f5e9; }
.s-待修复 { background: #fafafa; }
.s-需重做 { background: #fce4ec; }
.ri-object { font-weight: 600; min-width: 100px; }
.ri-type { color: #888; min-width: 60px; }
.ri-method { color: #555; flex: 1; }
.ri-status { font-size: 11px; color: #1976d2; }
.preview-result { margin-top: 10px; background: #fff; border: 1px solid #ddd; border-radius: 6px; padding: 10px; max-height: 320px; overflow: auto; }
.preview-result pre { margin: 0; font-size: 12px; line-height: 1.5; white-space: pre-wrap; word-break: break-all; }
</style>