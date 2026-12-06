<template>
  <section class="page" data-module="review_delegation">
    <header class="page-head">
      <div>
        <h2>委托审核</h2>
        <p class="page-desc">
          馆员按古籍与鉴定领域为专家限定审核权限，凭审核委托回执办理；协调员未受委托仅可查看状态。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-delegate" type="button" @click="openDelegate">
          办理委托审核
        </button>
        <button class="btn" type="button" @click="openOpinionPanel">专家鉴定办理端</button>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">委托回执总数</span>
        <strong class="stat-value">{{ rows.length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">有效委托</span>
        <strong class="stat-value">{{ countByStatus('有效委托') }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">撤回冲突待接续</span>
        <strong class="stat-value">{{ conflictCount }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已完成（最终确认）</span>
        <strong class="stat-value">{{ countByStatus('已完成') }}</strong>
      </article>
    </div>

    <form class="filter-bar" @submit.prevent="reload">
      <label class="filter-item">
        <span>古籍编号</span>
        <input v-model="filters['古籍编号']" data-testid="filter-book" placeholder="按古籍编号检索" />
      </label>
      <label class="filter-item">
        <span>鉴定领域</span>
        <input v-model="filters['鉴定领域']" placeholder="按鉴定领域检索" />
      </label>
      <label class="filter-item">
        <span>审核专家</span>
        <input v-model="filters['审核专家']" placeholder="按专家检索" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div class="table-scroll">
      <table class="data-table">
        <thead>
          <tr>
            <th>回执编号</th>
            <th>编目条目</th>
            <th>古籍编号</th>
            <th>鉴定领域</th>
            <th>审核专家</th>
            <th>轮次</th>
            <th>委托状态</th>
            <th>原意见</th>
            <th>最终意见</th>
            <th>接续自</th>
            <th>冲突</th>
            <th>办理</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="row.回执编号" :data-testid="`row-${row.回执编号}`" :data-status="row.委托状态">
            <td>{{ row.回执编号 }}</td>
            <td>#{{ row.编目条目 }}</td>
            <td>{{ row.古籍编号 }}</td>
            <td>{{ row.鉴定领域 }}</td>
            <td>{{ row.审核专家 }}</td>
            <td>第{{ row.审核轮次 }}轮</td>
            <td>{{ row.委托状态 }}</td>
            <td>{{ row.原意见状态 || '—' }}</td>
            <td>{{ row.最终意见编号 || '—' }}</td>
            <td>{{ row.接续自回执 || '—' }}</td>
            <td>
              <span v-if="row.冲突标记" class="conflict-tag">冲突待接续</span>
              <span v-else>—</span>
            </td>
            <td class="row-actions">
              <button class="link" type="button" @click="openDetail(row.回执编号)">回执详情</button>
              <button
                v-if="row.委托状态 === '有效委托'"
                class="link"
                type="button"
                @click="openWithdraw(row.回执编号)"
              >
                撤回委托
              </button>
              <button
                v-if="row.冲突标记"
                class="link"
                type="button"
                @click="openContinue(row)"
              >
                办理接续
              </button>
            </td>
          </tr>
          <tr v-if="!rows.length">
            <td colspan="12" class="empty-state">暂无委托审核记录，可先办理委托</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 办理委托 -->
    <div v-if="showDelegate" class="modal-backdrop" data-testid="delegate-modal">
      <form class="modal" @submit.prevent="submitDelegate">
        <h3>{{ delegateForm.接续自回执 ? '办理接续委托（同一轮审核）' : '办理委托审核' }}</h3>
        <label class="create-field">
          <span>编目条目 ID *</span>
          <input v-model="delegateForm.编目条目" data-testid="delegate-catalog" required />
        </label>
        <label class="create-field">
          <span>古籍编号 *（须与编目条目一致）</span>
          <input v-model="delegateForm.古籍编号" data-testid="delegate-book" required />
        </label>
        <label class="create-field">
          <span>鉴定领域 *</span>
          <input v-model="delegateForm.鉴定领域" data-testid="delegate-domain" placeholder="如 版本年代 / 主题分类" required />
        </label>
        <label class="create-field">
          <span>审核专家 *（权限仅限本回执的古籍与领域）</span>
          <input v-model="delegateForm.审核专家" data-testid="delegate-expert" required />
        </label>
        <label class="create-field">
          <span>办理人 *</span>
          <input v-model="delegateForm.办理人" required />
        </label>
        <label class="create-field">
          <span>办理人角色</span>
          <select v-model="delegateForm.办理人角色">
            <option>馆员</option>
            <option>协调员</option>
          </select>
        </label>
        <label v-if="delegateForm.接续自回执" class="create-field">
          <span>接续自回执</span>
          <input v-model="delegateForm.接续自回执" readonly />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showDelegate = false">取消</button>
          <button class="btn primary" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '取得审核委托回执' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 专家鉴定办理端 -->
    <div v-if="showOpinion" class="modal-backdrop" data-testid="opinion-modal">
      <form class="modal" @submit.prevent="submitOpinionForm">
        <h3>专家鉴定办理端 · 按回执提交</h3>
        <label class="create-field">
          <span>审核委托回执编号 *</span>
          <input v-model="opinionForm.回执编号" data-testid="opinion-receipt" required />
        </label>
        <label class="create-field">
          <span>专家署名 *</span>
          <input v-model="opinionForm.专家" required />
        </label>
        <label class="create-field">
          <span>办理人角色</span>
          <select v-model="opinionForm.办理人角色">
            <option>专家</option>
            <option>协调员</option>
          </select>
        </label>
        <label class="create-field">
          <span>实际鉴定意见 *</span>
          <input v-model="opinionForm.鉴定意见" required />
        </label>
        <label class="create-field">
          <span>原鉴定依据（最终确认时必填）</span>
          <input v-model="opinionForm.原鉴定依据" placeholder="如 刻工题名、避讳字、纸纹比对" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showOpinion = false">取消</button>
          <button class="btn" data-testid="opinion-submit" type="submit" :disabled="submitting">
            提交意见（受理）
          </button>
          <button class="btn primary" data-testid="opinion-confirm" type="button" :disabled="submitting" @click="confirmOpinionForm">
            最终确认
          </button>
        </div>
      </form>
    </div>

    <!-- 撤回委托 -->
    <div v-if="showWithdraw" class="modal-backdrop" data-testid="withdraw-modal">
      <form class="modal" @submit.prevent="submitWithdraw">
        <h3>撤回委托 {{ withdrawForm.回执编号 }}</h3>
        <p class="page-desc">
          若办理端已受理专家意见但尚未最终确认，撤回将登记冲突：原意见保留可追溯且不生效，须办理接续委托。
        </p>
        <label class="create-field">
          <span>办理人 *</span>
          <input v-model="withdrawForm.办理人" required />
        </label>
        <label class="create-field">
          <span>撤回原因</span>
          <input v-model="withdrawForm.撤回原因" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showWithdraw = false">取消</button>
          <button class="btn primary" type="submit" :disabled="submitting">确认撤回</button>
        </div>
      </form>
    </div>

    <!-- 回执详情（意见链 + 审计轨迹，保证可追溯） -->
    <div v-if="detail" class="modal-backdrop" data-testid="detail-modal" @click.self="detail = null">
      <div class="modal detail-modal">
        <h3>回执 {{ detail.回执编号 }} 详情</h3>
        <dl class="detail-grid">
          <dt>编目条目</dt><dd>#{{ detail.编目条目 }}（{{ detail.古籍编号 }}）</dd>
          <dt>鉴定领域</dt><dd>{{ detail.鉴定领域 }}</dd>
          <dt>审核专家</dt><dd>{{ detail.审核专家 }}</dd>
          <dt>审核轮次</dt><dd>第{{ detail.审核轮次 }}轮</dd>
          <dt>委托状态</dt><dd>{{ detail.委托状态 }}</dd>
          <dt>接续自回执</dt><dd>{{ detail.接续自回执 || '—' }}</dd>
          <dt>冲突说明</dt><dd>{{ detail.冲突说明 || '—' }}</dd>
        </dl>
        <h4>意见链（不可篡改，署名即归属）</h4>
        <table class="data-table">
          <thead>
            <tr><th>意见编号</th><th>专家</th><th>意见</th><th>原鉴定依据</th><th>状态</th><th>时间</th></tr>
          </thead>
          <tbody>
            <tr v-for="opinion in detail.意见链" :key="opinion.意见编号">
              <td>{{ opinion.意见编号 }}</td>
              <td>{{ opinion.审核专家 }}</td>
              <td>{{ opinion.鉴定意见 }}</td>
              <td>{{ opinion.原鉴定依据 || '—' }}</td>
              <td>{{ opinion.意见状态 }}</td>
              <td>{{ opinion.提交时间 }}</td>
            </tr>
            <tr v-if="!detail.意见链.length"><td colspan="6" class="empty-state">暂无意见</td></tr>
          </tbody>
        </table>
        <h4>审计轨迹</h4>
        <ul class="audit-list">
          <li v-for="(event, index) in detail.审计轨迹" :key="index">
            <strong>{{ event.时间 }} · {{ event.事件 }}</strong>
            <span>{{ event.角色 }} {{ event.操作人 }}：{{ event.说明 }}</span>
          </li>
        </ul>
        <div class="page-actions">
          <button class="btn primary" type="button" @click="detail = null">关闭</button>
        </div>
      </div>
    </div>

    <footer class="page-foot">
      <span>共 {{ rows.length }} 条委托回执</span>
      <span v-if="message" :class="messageOk ? 'ok-text' : 'error-text'">{{ message }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  confirmOpinion,
  createDelegation,
  getReceipt,
  listDelegations,
  submitOpinion,
  withdrawDelegation,
  type DelegationRow,
} from '@/api/review-delegation'

const rows = ref<DelegationRow[]>([])
const filters = ref<Record<string, string>>({})
const message = ref('')
const messageOk = ref(true)
const submitting = ref(false)

const showDelegate = ref(false)
const showOpinion = ref(false)
const showWithdraw = ref(false)
const detail = ref<DelegationRow | null>(null)

const delegateForm = ref<Record<string, string>>({})
const opinionForm = ref<Record<string, string>>({})
const withdrawForm = ref<Record<string, string>>({})

const conflictCount = computed(
  () => rows.value.filter((row) => row.冲突标记 && row.委托状态 === '已撤回').length,
)

function countByStatus(status: string): number {
  return rows.value.filter((row) => row.委托状态 === status).length
}

function flash(ok: boolean, text: string) {
  messageOk.value = ok
  message.value = text
}

function resetFilters() {
  filters.value = {}
  void reload()
}

async function reload() {
  try {
    const payload = await listDelegations(filters.value)
    rows.value = payload.items as DelegationRow[]
  } catch (error) {
    flash(false, error instanceof Error ? error.message : '委托台账读取失败')
  }
}

function openDelegate() {
  delegateForm.value = { 编目条目: '', 古籍编号: '', 鉴定领域: '', 审核专家: '', 办理人: '', 办理人角色: '馆员', 接续自回执: '' }
  message.value = ''
  showDelegate.value = true
}

function openContinue(row: DelegationRow) {
  delegateForm.value = {
    编目条目: String(row.编目条目),
    古籍编号: row.古籍编号,
    鉴定领域: row.鉴定领域,
    审核专家: '',
    办理人: row.办理人,
    办理人角色: '馆员',
    接续自回执: row.回执编号,
  }
  showDelegate.value = true
}

async function submitDelegate() {
  submitting.value = true
  try {
    const values: Record<string, string | number | null> = { ...delegateForm.value }
    values.编目条目 = Number(delegateForm.value.编目条目)
    if (!delegateForm.value.接续自回执) values.接续自回执 = null
    const result = await createDelegation(values)
    flash(result.ok, result.message)
    if (result.ok) showDelegate.value = false
    await reload()
  } finally {
    submitting.value = false
  }
}

function openOpinionPanel() {
  opinionForm.value = { 回执编号: '', 专家: '', 办理人角色: '专家', 鉴定意见: '', 原鉴定依据: '' }
  message.value = ''
  showOpinion.value = true
}

async function submitOpinionForm() {
  submitting.value = true
  try {
    const { 回执编号, ...values } = opinionForm.value
    const result = await submitOpinion(回执编号, values)
    flash(result.ok, result.message)
    await reload()
  } finally {
    submitting.value = false
  }
}

async function confirmOpinionForm() {
  submitting.value = true
  try {
    const { 回执编号, ...values } = opinionForm.value
    const result = await confirmOpinion(回执编号, values)
    flash(result.ok, result.message)
    await reload()
  } finally {
    submitting.value = false
  }
}

function openWithdraw(receiptNo: string) {
  withdrawForm.value = { 回执编号: receiptNo, 办理人: '', 撤回原因: '', 办理人角色: '馆员' }
  message.value = ''
  showWithdraw.value = true
}

async function submitWithdraw() {
  submitting.value = true
  try {
    const { 回执编号, ...values } = withdrawForm.value
    const result = await withdrawDelegation(回执编号, values)
    flash(result.ok, result.message)
    if (result.ok) showWithdraw.value = false
    await reload()
  } finally {
    submitting.value = false
  }
}

async function openDetail(receiptNo: string) {
  try {
    detail.value = await getReceipt(receiptNo)
  } catch (error) {
    flash(false, error instanceof Error ? error.message : '回执读取失败')
  }
}

onMounted(reload)
</script>

<style scoped>
.conflict-tag {
  color: #b42318;
  font-weight: 700;
}
.ok-text {
  color: #175849;
}
.detail-modal {
  width: min(880px, 100%);
}
.detail-grid {
  display: grid;
  grid-template-columns: 120px 1fr;
  gap: 6px 12px;
  margin: 8px 0 16px;
  font-size: 13px;
}
.detail-grid dt {
  color: var(--muted);
}
.detail-grid dd {
  margin: 0;
}
.audit-list {
  list-style: none;
  padding: 0;
  margin: 8px 0;
  font-size: 12px;
}
.audit-list li {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 6px 0;
  border-bottom: 1px solid var(--border);
}
select {
  width: 100%;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 8px;
  font: inherit;
}
</style>
