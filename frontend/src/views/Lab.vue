<template>
  <div class="lab-page">
    <div class="lab-columns">
      <!-- 左栏：树形选择 -->
      <div class="col-left">
        <div class="card tree-card">
          <div class="section-title">
            <h3>📚 选择范围</h3>
            <div class="row" style="gap:8px">
              <button class="ghost" @click="selectAll">全选</button>
              <button class="ghost" @click="clearSel">清空</button>
            </div>
          </div>

          <div class="type-filter">
            <label class="tf-check"><input type="checkbox" v-model="showPersonal" /> <span>个人知识库</span></label>
            <label class="tf-check"><input type="checkbox" v-model="showTeam" /> <span>团队知识库</span></label>
            <span v-if="!showPersonal && !showTeam" class="tf-warn">请至少勾选一类</span>
          </div>

          <div class="field search-field">
            <div class="search-box">
              <input v-model="docQuery" placeholder="🔎 过滤文档名（可选）" />
              <button v-if="docQuery" class="search-clear" @click="docQuery = ''">×</button>
            </div>
          </div>

          <div v-if="visibleTree.length" class="kb-tree">
            <div v-for="kb in visibleTree" :key="kb.id" class="tree-node" :class="kb.team_id ? 'is-team' : 'is-personal'">
              <div class="kb-row">
                <span
                  class="tri-check"
                  :class="kbState(kb)"
                  @click="toggleKb(kb)"
                  :title="kbState(kb) === 'checked' ? '取消全选' : '全选该库文档'"
                >{{ kbState(kb) === 'checked' ? '✓' : kbState(kb) === 'partial' ? '−' : '' }}</span>
                <span class="kb-toggle" @click="kb.expanded = !kb.expanded">{{ kb.expanded ? '▾' : '▸' }}</span>
                <span class="kb-name" @click="kb.expanded = !kb.expanded">{{ kb.name }}</span>
                <span class="kb-type" :class="kb.team_id ? 'team' : 'personal'" :title="kb.team_id ? `团队知识库${kb.team_name ? ' · ' + kb.team_name : ''}` : '个人知识库'">{{ kb.team_id ? '团队' : '个人' }}</span>
                <span class="muted kb-count">{{ kb.docs.length }} 文档</span>
              </div>
              <div v-if="kb.expanded" class="doc-list">
                <label v-for="d in kb.docs" :key="d.id" class="doc-check">
                  <input type="checkbox" :value="d.id" v-model="selectedDocIds" />
                  <span>{{ d.filename }}</span>
                </label>
                <div v-if="!kb.docs.length" class="hint">该库暂无可用文档</div>
              </div>
            </div>
          </div>
          <div v-else-if="!tree.length" class="hint">暂无知识库，请先创建知识库并上传文档。<router-link to="/kbs" class="hint-link">前往「知识库」→</router-link></div>
          <div v-else class="hint">当前勾选的类型下没有匹配的知识库{{ docQuery ? `（文档名含「${docQuery}」）` : '' }}。</div>

          <div v-if="!selectedDocIds.length" class="warn">
            ⚠ 未选择文档：请先在左侧勾选知识库或展开后勾选文档，再点击召回测试或问答。
          </div>
          <div v-else class="hint">已选 {{ selectedDocIds.length }} 个文档{{ docQuery ? ` · 列表已按「${docQuery}」过滤` : '' }}。</div>
        </div>
      </div>

      <!-- 右栏：提问 + 结果 -->
      <div class="col-right">
        <div class="card ask-card">
          <div class="section-title"><h3>💬 提问</h3></div>
          <ParamsSourceBar :items="effParams" />
          <div class="ask-grid">
            <div class="ask-main">
              <input v-model="query" class="ask-input" placeholder="输入问题，回车开始召回" @keyup.enter="doRetrieve" />
              <div class="row ask-btns">
                <button @click="doRetrieve" :disabled="!query || busy">召回测试</button>
                <button class="primary" @click="doAsk" :disabled="!query || !qaEnabled || busy">问答</button>
              </div>
            </div>
            <div class="ask-side">
              <div class="iface-grid">
                <label>向量化接口
                  <select v-model="embedProfileId">
                    <option value="">各库自身绑定（推荐）</option>
                    <option v-for="p in embProfiles" :key="p.id" :value="p.id">{{ p.name }} · {{ p.model || '自动' }}</option>
                  </select>
                </label>
                <label>问答接口
                  <select v-model="qaProfileId">
                    <option value="">默认问答接口</option>
                    <option v-for="p in qaProfiles" :key="p.id" :value="p.id">{{ p.name }} · {{ p.model }}</option>
                  </select>
                </label>
                <label>重排序接口
                  <select v-model="rerankProfileId">
                    <option value="">自动选择（团队默认 → 个人默认）</option>
                    <optgroup v-if="rerankProfiles.length" label="个人接口">
                      <option v-for="p in rerankProfiles" :key="p.id" :value="p.id">{{ p.name }} · {{ p.model || '重排模型' }}</option>
                    </optgroup>
                    <optgroup v-for="g in teamRerankGroups" :key="g.teamId" :label="g.teamName">
                      <option v-for="p in g.profiles" :key="p.id" :value="p.id">{{ p.name }} · {{ p.model || '重排模型' }}</option>
                    </optgroup>
                  </select>
                </label>
              </div>
              <div class="params">
                <label>Top-K <input v-model.number="topK" type="number" min="1" max="20" @input="touched.top_k = true" /></label>
                <label>阈值 <input v-model.number="threshold" type="number" step="0.05" min="0" max="1" @input="touched.threshold = true" /></label>
                <label class="check"><input v-model="hybrid" type="checkbox" @change="touched.hybrid = true" /> 混合检索</label>
                <label class="check" :title="cfgDefaults.rerank ? '默认开启（跟随设置），可在此临时关闭做对比' : '默认关闭（跟随设置），可在此临时开启做对比'">
                  <input v-model="rerankOn" type="checkbox" @change="touched.rerank = true" /> ✨ 重排序
                </label>
              </div>
            </div>
          </div>
          <p class="hint">
            ✨ 重排序：先粗排召回候选片段，再用重排序接口精排取 Top-K；未配置接口或调用失败时自动回退粗排，不影响检索与问答。
            <template v-if="!rerankProfiles.length && !teamRerankGroups.length">当前还没有可用的重排序接口，可在「模型接口」页（个人或团队）添加。</template>
          </p>
          <p class="hint">向量化接口默认按各知识库创建时绑定的接口；仅当你确认接口与库向量兼容时才手动切换。</p>
          <p v-if="!qaEnabled" class="hint">问答未启用：可在「模型接口」配置问答接口与 API Key。</p>
        </div>

        <div class="card result-card">
          <div class="section-title"><h3>🖥 结果区</h3><button v-if="resultReady" class="ghost" @click="clearResult">清空</button></div>
          <div v-if="!resultReady" class="empty empty-center">
            <div class="emoji">🔬</div>在左侧勾选文档，输入问题开始召回测试或问答
            <div class="empty-actions">
              <button class="primary" :disabled="busy" @click="askExample">试试示例问题</button>
            </div>
          </div>
          <div v-else-if="busy" class="empty empty-center"><div class="emoji">⏳</div>{{ waitingMsg }}</div>
          <template v-else>
            <div class="result-scroll">
            <div v-if="answer" class="answer-box"><div style="white-space:pre-wrap">{{ answer }}</div></div>
            <FeedbackBar
              v-if="answer && qaId"
              :qa-id="qaId"
              :feedback="feedback"
              @change="feedback = $event"
            />
            <div v-if="rerankMeta && rerankMeta.enabled" class="rr-meta" :class="rerankMeta.applied ? 'ok' : 'warn'">
              <template v-if="rerankMeta.applied">
                ✨ 已重排序 · {{ rerankMeta.profile_name || '重排序接口' }}<template v-if="rerankMeta.model">（{{ rerankMeta.model }}）</template>
                · 候选 {{ rerankMeta.candidates }} 条 → 展示 {{ items.length }} 条 · 耗时 {{ rerankMeta.elapsed_ms }}ms
              </template>
              <template v-else>
                ⚠ 重排序未生效：{{ fallbackLabel(rerankMeta.fallback_reason) }}，本次已回退粗排顺序
              </template>
            </div>
            <h4 v-if="items.length" class="result-head">
              📎 引用 / 召回来源（{{ items.length }}）
              <span class="click-hint">点击结果查看片段全文与分数详情</span>
              <span class="spacer"></span>
              <button class="ghost small" title="把本次问题与期望命中的资料固化为评测用例，之后可在「检索评测」里用不同参数回归对比" @click="openEvalModal">＋ 转为评测用例</button>
            </h4>
            <div v-if="items.length" class="result-list">
            <div
              v-for="it in pagedItems"
              :key="it.chunk_id"
              class="result clickable"
              role="button"
              tabindex="0"
              title="点击查看片段全文、重排前后分数与排名"
              @click="openDetail(it)"
              @keyup.enter="openDetail(it)"
            >
              <div class="row">
                <b>[{{ (resultPage - 1) * resultPageSize + items.indexOf(it) + 1 }}] <span v-if="it.kb_name" class="tag kb-tag">{{ it.kb_name }}</span> {{ it.filename }} · 第{{ it.chunk_index+1 }}块</b>
                <span class="tag" :title="rerankApplied ? '精排分（归一化）' + (it.rerank_score != null ? ' · 原始分 ' + it.rerank_score : '') : '召回分（向量 / 融合分）'">{{ it.score }}</span>
                <span v-if="rerankApplied" class="tag score-recall" title="粗排分（向量 / 融合分）">粗排 {{ it.recall_score }}</span>
                <div class="spacer"></div>
                <button class="ghost" @click.stop="openDetail(it)">🧾 片段与分数</button>
                <button class="ghost" @click.stop="locate(it)">📍 定位原文</button>
              </div>
              <pre>{{ it.content }}</pre>
            </div>
            </div>
            <div v-if="!items.length" class="empty">未命中，可尝试调低阈值或勾选混合检索。</div>
            <div v-if="items.length > resultPageSize" class="pager-mini">
              <button :disabled="resultPage <= 1" @click="resultPage--">‹ 上一页</button>
              <span class="muted">第 {{ resultPage }} / {{ resultPages }} 页</span>
              <button :disabled="resultPage >= resultPages" @click="resultPage++">下一页 ›</button>
            </div>
            <p class="hint" v-if="modelFingerprint">Embedding: {{ modelFingerprint }}</p>
            </div>
          </template>
        </div>
      </div>
    </div>

    <!-- 召回片段详情（点击结果或「片段与分数」打开） -->
    <RecallDetail
      v-if="detailItem"
      :item="detailItem"
      :rank="detailRank"
      :rerank="rerankApplied"
      :meta="rerankMeta"
      :locatable="true"
      @close="detailItem = null"
      @locate="onDetailLocate"
    />

    <!-- 源文档预览弹层 -->
    <transition name="modal">
      <div v-if="previewDoc" class="modal-mask" @click.self="previewDoc=null">
        <div class="modal preview-modal">
          <div class="modal-head"><h3>源文档 · {{ previewDoc.filename }}</h3><button class="secondary" @click="previewDoc=null">关闭</button></div>
          <SourcePreview :doc="previewDoc" :focus="previewFocus" :page-size="200" />
        </div>
      </div>
    </transition>
    <!-- 「转为评测用例」弹窗：把本次问题与期望命中的资料固化为评测用例 -->
    <transition name="modal">
      <div v-if="evalModal" class="modal-mask" @click.self="evalModal = false">
        <div class="modal eval-modal">
          <div class="modal-head"><h3>＋ 转为评测用例</h3><button class="secondary" @click="evalModal = false">关闭</button></div>
          <p class="hint" style="margin-top:0">
            把本次问题与期望命中的资料固化为评测用例，之后可在「检索评测」里用不同参数回归对比。
            这里只记录<b>问题与判据</b>，参数由评测时另选。
          </p>
          <div class="ef-row">
            <label class="ef-l">问题</label>
            <input v-model="evalForm.query" placeholder="输入问题" />
          </div>
          <div class="ef-row">
            <label class="ef-l">期望命中文档 <span class="muted">（从本次召回结果勾选，按文档 ID 精确判定）</span></label>
            <div class="doc-picker">
              <label v-for="d in candidateDocs" :key="d.doc_id" class="doc-opt">
                <input type="checkbox" :value="d.doc_id" v-model="evalForm.doc_ids" />
                <span>{{ d.filename }} <span v-if="d.kb_name" class="muted">· {{ d.kb_name }}</span></span>
              </label>
              <div v-if="!candidateDocs.length" class="hint">本次没有召回结果（或片段未带文档 ID），可在下方填写期望关键词</div>
            </div>
          </div>
          <div class="ef-row">
            <label class="ef-l">期望关键词 <span class="muted">（可选，多个用 | 或空格分隔，片段 / 文件名包含任一即算命中）</span></label>
            <input v-model="evalForm.kw" placeholder="例如：年假|请假流程" />
          </div>
          <div class="ef-row">
            <label class="ef-l">加入评测集</label>
            <select v-model="evalForm.dataset_id">
              <option value="">＋ 新建评测集</option>
              <option v-for="d in evalDatasets" :key="d.id" :value="d.id">
                {{ d.name }}（{{ d.case_count }} 条{{ d.owner ? ' · 他人' : '' }}）
              </option>
            </select>
          </div>
          <div v-if="!evalForm.dataset_id" class="ef-row">
            <label class="ef-l">新评测集名称</label>
            <input v-model="evalForm.new_name" placeholder="例如：实验室固化用例" />
          </div>
          <div class="ef-row">
            <label class="ef-l">备注</label>
            <input v-model="evalForm.note" placeholder="可选" />
          </div>
          <div class="row ef-foot">
            <span class="spacer"></span>
            <button class="secondary" @click="evalModal = false">取消</button>
            <button class="primary" :disabled="savingEval || !evalForm.query.trim()" @click="submitEvalCase(false)">保存</button>
            <button class="primary" :disabled="savingEval || !evalForm.query.trim()" @click="submitEvalCase(true)">保存并去评测</button>
          </div>
        </div>
      </div>
    </transition>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, onActivated } from 'vue'
import { useRouter } from 'vue-router'
import { get, post, toast } from '../api'
import SourcePreview from '../components/SourcePreview.vue'
import RecallDetail from '../components/RecallDetail.vue'
import FeedbackBar from '../components/FeedbackBar.vue'
import ParamsSourceBar from '../components/layout/ParamsSourceBar.vue'

const kbs = ref([])
const tree = ref([])          // [{id,name,expanded,docs:[{id,filename}]}]
const selectedDocIds = ref([])
const docQuery = ref('')
// 知识库类型筛选：个人 / 团队，默认都勾选（两类都显示）
const showPersonal = ref(true)
const showTeam = ref(true)
const query = ref('')
const topK = ref(5)
const threshold = ref(0)
const hybrid = ref(true)
const busy = ref(false)
const qaEnabled = ref(true)
const waitingMsg = ref('')
const embProfiles = ref([])
const qaProfiles = ref([])
const embedProfileId = ref('')
const qaProfileId = ref('')
const rerankProfiles = ref([])
const teamRerankGroups = ref([])   // [{teamId, teamName, profiles:[...]}]
const rerankProfileId = ref('')
const rerankOn = ref(true)
// 表单里哪些项被本次手动改过（改过的项来源标「本页调整」，其余沿用默认）
const touched = reactive({ top_k: false, threshold: false, hybrid: false, rerank: false })
// 默认值的生效值与来源（personal=个人设置 / system=系统默认），来自 /api/config
const cfgDefaults = reactive({
  top_k: 5, threshold: 0, hybrid: true, rerank: true,
  src: { top_k: 'system', threshold: 'system', hybrid: 'system', rerank: 'system' },
})
const rerankMeta = ref(null)       // 本次检索/问答返回的 rerank 元信息

const resultReady = ref(false)
const rerankApplied = computed(() => !!rerankMeta.value?.applied)
const answer = ref('')
const qaId = ref(0)          // 本次问答的 qa_history.id（网页渠道才有，用于人工反馈）
const feedback = ref(null)   // 本次问答已提交的反馈（_feedback_out）
const items = ref([])
const modelFingerprint = ref('')
const resultPage = ref(1)
const resultPageSize = 3

const previewDoc = ref(null)
const previewFocus = ref(null)
const detailItem = ref(null)
const detailRank = ref(1)

// ---------- 转为评测用例 ----------
const router = useRouter()
const evalModal = ref(false)
const savingEval = ref(false)
const evalDatasets = ref([])
const evalForm = reactive({ query: '', doc_ids: [], kw: '', dataset_id: '', new_name: '', note: '' })

// 本次召回结果里去重后的文档，供勾选「期望命中文档」
const candidateDocs = computed(() => {
  const seen = new Map()
  for (const it of items.value) {
    if (it.doc_id && !seen.has(it.doc_id)) {
      seen.set(it.doc_id, { doc_id: it.doc_id, filename: it.filename || `文档 #${it.doc_id}`, kb_name: it.kb_name || '' })
    }
  }
  return [...seen.values()]
})

async function openEvalModal() {
  evalForm.query = query.value
  evalForm.doc_ids = candidateDocs.value.length ? [candidateDocs.value[0].doc_id] : []
  evalForm.kw = ''
  evalForm.dataset_id = evalDatasets.value.length ? evalDatasets.value[0].id : ''
  evalForm.new_name = ''
  evalForm.note = `来自实验室：Top-K ${topK.value} · 阈值 ${threshold.value} · 混合${hybrid.value ? '开' : '关'} · 重排${rerankOn.value ? '开' : '关'}`
  evalModal.value = true
  try {
    evalDatasets.value = await get('/api/eval/datasets', { silent: true })
    if (!evalForm.dataset_id && evalDatasets.value.length) evalForm.dataset_id = evalDatasets.value[0].id
  } catch { /* 拿不到列表时仍可新建 */ }
}

async function submitEvalCase(goRun) {
  const q = evalForm.query.trim()
  if (!q) return
  const docs = candidateDocs.value
    .filter(d => evalForm.doc_ids.includes(d.doc_id))
    .map(d => ({ doc_id: d.doc_id, name: d.filename }))
  if (!docs.length && !evalForm.kw.trim()) {
    toast('请至少勾选一个期望命中文档，或填写期望关键词', 'error')
    return
  }
  savingEval.value = true
  try {
    let dsId = Number(evalForm.dataset_id || 0)
    if (!dsId) {
      const name = evalForm.new_name.trim() || '实验室固化用例'
      const kb = singleKb.value
      const ds = await post('/api/eval/datasets', {
        name, kb_id: kb ? kb.id : 0, kb_ids: kb ? [kb.id] : [],
        description: '由「问答实验」把验证有效的问题固化而来',
      })
      dsId = ds.id
      evalDatasets.value = [ds, ...evalDatasets.value]
    }
    await post(`/api/eval/datasets/${dsId}/cases`, {
      query: q, expected_docs: docs, expected_kw: evalForm.kw.trim(), note: evalForm.note.trim(),
    })
    evalModal.value = false
    const dsName = (evalDatasets.value.find(d => d.id === dsId) || {}).name || '评测集'
    toast(`已加入评测集「${dsName}」`, 'success')
    if (goRun) router.push({ path: '/eval', query: { dataset: String(dsId) } })
  } catch { /* api 层已提示 */ } finally { savingEval.value = false }
}

function openDetail(it) {
  detailItem.value = it
  detailRank.value = Math.max(1, items.value.indexOf(it) + 1)
}
function onDetailLocate(it) {
  detailItem.value = null
  locate(it)
}

onActivated(async () => {
  // keep-alive 缓存：每次进入都拉最新数据（接口列表、知识库、文档树），
  // 保证设置页新增的模型/接口在切回时立即可见。
  const [kbRes, cfg] = await Promise.all([get('/api/kbs'), get('/api/config')])
  kbs.value = kbRes || []
  qaEnabled.value = !!cfg.qa_enabled
  applyConfigDefaults(cfg || {})
  try { embProfiles.value = await get('/api/profiles/embedding') } catch { embProfiles.value = [] }
  try { qaProfiles.value = await get('/api/profiles/qa') } catch { qaProfiles.value = [] }
  try { rerankProfiles.value = await get('/api/profiles/rerank') } catch { rerankProfiles.value = [] }
  try {
    const ts = await get('/api/teams')
    const groups = await Promise.all((ts.items || []).map(async (t) => {
      try {
        const ps = await get(`/api/teams/${t.id}/profiles/rerank`)
        return { teamId: t.id, teamName: t.name, profiles: ps || [] }
      } catch { return null }
    }))
    teamRerankGroups.value = groups.filter(g => g && g.profiles.length)
  } catch { teamRerankGroups.value = [] }
  // 保留各库原有的展开状态，避免刷新后全部收起
  const expandedMap = new Map(tree.value.map(k => [k.id, k.expanded]))
  // 并发加载每个库的文档，构建树
  const trees = await Promise.all(kbs.value.map(async (k) => {
    let docs = []
    try { docs = await get(`/api/kbs/${k.id}/document-list`) } catch {}
    // 默认全部收起，需要手动展开勾选文档
    return {
      id: k.id, name: k.name, team_id: k.team_id || null, team_name: k.team_name || '',
      expanded: expandedMap.get(k.id) === true, docs: docs || [],
    }
  }))
  tree.value = trees
})

// 把 /api/config 给的默认值填入表单（只填本次没手动改过的项）
function applyConfigDefaults(cfg) {
  cfgDefaults.top_k = Number(cfg.default_top_k ?? 5)
  cfgDefaults.threshold = Number(cfg.default_threshold ?? 0)
  cfgDefaults.hybrid = cfg.hybrid_enabled !== false
  cfgDefaults.rerank = cfg.rerank_enabled !== false
  cfgDefaults.src = cfg.defaults_source || { top_k: 'system', threshold: 'system', hybrid: 'system', rerank: 'system' }
  if (!touched.top_k) topK.value = cfgDefaults.top_k
  if (!touched.threshold) threshold.value = cfgDefaults.threshold
  if (!touched.hybrid) hybrid.value = cfgDefaults.hybrid
  if (!touched.rerank) rerankOn.value = cfgDefaults.rerank
}

// 知识库是否在当前勾选的类型范围内（个人 / 团队）
function kbTypeVisible(kb) {
  return kb.team_id ? showTeam.value : showPersonal.value
}
const visibleTree = computed(() => {
  const kw = docQuery.value.trim().toLowerCase()
  return tree.value
    .filter(kbTypeVisible)
    .map(kb => (kw
      ? { ...kb, docs: kb.docs.filter(d => (d.filename || '').toLowerCase().includes(kw)) }
      : kb))
    .filter(kb => kb.docs.length)
})
// 取消某类勾选时，把该类已选中的文档移出选择，避免选了却看不见
watch([showPersonal, showTeam], () => {
  if (!tree.value.length) return
  const keep = new Set()
  tree.value.forEach(kb => { if (kbTypeVisible(kb)) kb.docs.forEach(d => keep.add(d.id)) })
  const next = selectedDocIds.value.filter(id => keep.has(id))
  if (next.length !== selectedDocIds.value.length) selectedDocIds.value = next
})

function kbState(kb) {
  if (!kb.docs.length) return ''
  const sel = kb.docs.filter(d => selectedDocIds.value.includes(d.id)).length
  if (sel === kb.docs.length) return 'checked'
  if (sel > 0) return 'partial'
  return ''
}
function toggleKb(kb) {
  const ids = kb.docs.map(d => d.id)
  if (kbState(kb) === 'checked') {
    selectedDocIds.value = selectedDocIds.value.filter(id => !ids.includes(id))
  } else {
    const set = new Set(selectedDocIds.value)
    ids.forEach(id => set.add(id))
    selectedDocIds.value = [...set]
  }
}
function selectAll() {
  // 只全选当前筛选条件（类型 + 文档名过滤）下可见的文档
  const set = new Set(selectedDocIds.value)
  visibleTree.value.forEach(kb => kb.docs.forEach(d => set.add(d.id)))
  selectedDocIds.value = [...set]
}
function clearSel() { selectedDocIds.value = [] }

const resultPages = computed(() => Math.max(1, Math.ceil(items.value.length / resultPageSize)))
const pagedItems = computed(() => items.value.slice((resultPage.value - 1) * resultPageSize, resultPage.value * resultPageSize))

function fallbackLabel(reason) {
  if (!reason) return '重排序接口调用失败'
  if (reason === 'circuit_open') return '重排序接口连续失败已熔断，稍后自动恢复'
  return reason
}

function payload() {
  const payload = {
    query: query.value,
    top_k: topK.value,
    threshold: threshold.value,
    hybrid: hybrid.value,
    // 需在左侧显式勾选文档后才允许检索
    doc_ids: selectedDocIds.value.slice(),
  }
  if (embedProfileId.value) payload.embed_profile_id = embedProfileId.value
  if (qaProfileId.value) payload.qa_profile_id = qaProfileId.value
  // 重排序：默认不传，后端按用户设置自动决定；手动切换后才显式传布尔值
  if (rerankOn.value !== cfgDefaults.rerank) payload.rerank = rerankOn.value
  if (rerankProfileId.value) payload.rerank_profile_id = rerankProfileId.value
  return payload
}

function profileName(list, id) {
  const hit = (list || []).find(p => String(p.id) === String(id))
  return hit ? hit.name : ''
}

// 选中文档全部落在同一个知识库时才能说清「库级」覆盖值
const singleKb = computed(() => {
  if (!selectedDocIds.value.length) return null
  const kbOf = new Map()
  tree.value.forEach(kb => kb.docs.forEach(d => kbOf.set(d.id, kb.id)))
  const ids = new Set(selectedDocIds.value.map(id => kbOf.get(id)).filter(Boolean))
  if (ids.size !== 1) return null
  const [kid] = [...ids]
  return kbs.value.find(k => k.id === kid) || null
})

// 「本次生效参数」提示条数据：值 + 来源（本页调整 / 库级 / 个人设置 / 系统默认）
const effParams = computed(() => {
  const out = [
    { label: 'Top-K', value: String(topK.value), source: touched.top_k ? 'form' : cfgDefaults.src.top_k },
    { label: '相似度阈值', value: String(threshold.value), source: touched.threshold ? 'form' : cfgDefaults.src.threshold },
    { label: '混合检索', value: hybrid.value ? '开' : '关', source: touched.hybrid ? 'form' : cfgDefaults.src.hybrid },
    { label: '重排序', value: rerankOn.value ? '开' : '关', source: touched.rerank ? 'form' : cfgDefaults.src.rerank },
  ]
  const kb = singleKb.value
  if (embedProfileId.value) {
    out.push({ label: '向量化接口', value: profileName(embProfiles.value, embedProfileId.value) || `#${embedProfileId.value}`, source: 'form' })
  } else {
    out.push({ label: '向量化接口', value: kb?.embed_profile_name ? `${kb.embed_profile_name}（库绑定）` : '各库自身绑定', source: 'kb' })
  }
  if (rerankProfileId.value) {
    const pool = [...rerankProfiles.value, ...teamRerankGroups.value.flatMap(g => g.profiles)]
    out.push({ label: '重排接口', value: profileName(pool, rerankProfileId.value) || `#${rerankProfileId.value}`, source: 'form' })
  } else if (!rerankOn.value) {
    out.push({ label: '重排接口', value: '未启用重排', source: 'form' })
  } else if (kb && kb.rerank_profile_name) {
    out.push({ label: '重排接口', value: kb.rerank_profile_name, source: 'kb' })
  } else {
    out.push({ label: '重排接口', value: '自动（团队默认 → 个人默认）', source: 'system' })
  }
  if (kb && rerankOn.value) {
    if (kb.rerank_candidate_multiplier) out.push({ label: '候选池倍率', value: `×${kb.rerank_candidate_multiplier}`, source: 'kb' })
    if (kb.rerank_min_score !== null && kb.rerank_min_score !== undefined && kb.rerank_min_score >= 0) {
      out.push({ label: '精排过滤线', value: String(kb.rerank_min_score), source: 'kb' })
    }
  }
  return out
})

// 空态主按钮：填入一条示例问题并立即用当前参数跑一次召回
function askExample() {
  query.value = '知识库支持哪些文件格式，分别是怎么切块的？'
  doRetrieve()
}

function noDocWarn() {
  if (selectedDocIds.value.length) return false
  toast('未选择文档，请先在左侧勾选知识库或文档', 'error')
  return true
}

async function doRetrieve() {
  if (!query.value.trim()) return
  if (noDocWarn()) return
  detailItem.value = null
  busy.value = true; resultReady.value = true; answer.value = ''
  qaId.value = 0; feedback.value = null
  waitingMsg.value = '检索中…'
  try {
    const r = await post('/api/retrieve', payload())
    items.value = r.items || []; modelFingerprint.value = r.model_fingerprint
    rerankMeta.value = r.rerank || null
    resultPage.value = 1
  } catch (e) { /* 失败原因已由 api 层统一提示（含标题） */ }
  finally { busy.value = false }
}
async function doAsk() {
  if (!query.value.trim()) return
  if (noDocWarn()) return
  detailItem.value = null
  busy.value = true; resultReady.value = true
  waitingMsg.value = '生成回答中…'
  try {
    const r = await post('/api/ask', payload())
    answer.value = r.answer; items.value = r.sources || []
    qaId.value = Number(r.qa_id || 0); feedback.value = null
    rerankMeta.value = r.rerank || null
    resultPage.value = 1
  } catch (e) { /* 失败原因已由 api 层统一提示（含标题） */ }
  finally { busy.value = false }
}
function clearResult() {
  resultReady.value = false; answer.value = ''; items.value = []; rerankMeta.value = null; resultPage.value = 1
  qaId.value = 0; feedback.value = null
  detailItem.value = null
}

function locate(it) {
  previewDoc.value = { id: it.doc_id, filename: it.filename }
  previewFocus.value = {
    char_start: it.char_start ?? -1, char_end: it.char_end ?? -1,
    page: it.page ?? 0, heading_path: it.heading_path || '', active: true,
    content: it.content || '',   // 快照正文：原文档已删除/重建时兜底展示
  }
}
</script>

<style scoped>
.lab-page { height: 100%; min-height: 0; }
.lab-columns { display: grid; grid-template-columns: minmax(0, 360px) minmax(0, 1fr); gap: 18px; height: 100%; min-height: 0; }
.col-left, .col-right { min-width: 0; min-height: 0; display: flex; flex-direction: column; gap: 18px; }
.section-title { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; flex-shrink: 0; }
.section-title h3 { font-size: 16px; }

.tree-card { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.type-filter { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; margin-bottom: 10px; flex-shrink: 0; }
.tf-check { display: inline-flex; align-items: center; gap: 5px; font-size: 12.5px; color: var(--text); cursor: pointer; padding: 3px 9px; border: 1px solid var(--line); border-radius: 999px; background: #fff; user-select: none; }
.tf-check input { width: 14px; height: 14px; margin: 0; accent-color: var(--primary); }
.tf-check:has(input:checked) { border-color: #b9b8f5; background: var(--primary-soft, #eef0ff); color: var(--primary); font-weight: 600; }
.tf-warn { font-size: 12px; color: #a86a00; }
.kb-type { font-size: 11px; line-height: 1; padding: 3px 6px; border-radius: 5px; flex-shrink: 0; font-weight: 600; }
.kb-type.personal { background: #eef2ff; color: #4f46e5; }
.kb-type.team { background: #e6f7f1; color: #0e7a5f; }
.tree-node.is-team .kb-row { background: #f6fbf9; }
.search-field { margin-bottom: 10px; flex-shrink: 0; }
.search-box { display: flex; align-items: center; gap: 8px; border: 1px solid var(--line); border-radius: 8px; padding: 0 10px; }
.search-box input { flex: 1; border: 0; outline: 0; padding: 9px 0; }
.search-clear { border: 0; background: transparent; color: var(--muted); font-size: 18px; cursor: pointer; }
.kb-tree { flex: 1; min-height: 0; overflow: auto; }
.tree-node { border: 1px solid var(--line-soft); border-radius: 9px; margin-bottom: 8px; overflow: hidden; }
.kb-row { display: flex; align-items: center; gap: 8px; padding: 9px 10px; background: #fafbff; }
.tri-check { width: 16px; height: 16px; flex-shrink: 0; border: 1.5px solid #b9c0d0; border-radius: 4px; background: #fff; color: #fff; font-size: 12px; line-height: 13px; text-align: center; cursor: pointer; user-select: none; }
.tri-check.checked { background: var(--primary); border-color: var(--primary); }
.tri-check.partial { background: var(--primary-2); border-color: var(--primary-2); }
.kb-toggle { cursor: pointer; color: var(--muted); width: 14px; text-align: center; }
.kb-name { font-weight: 600; font-size: 13px; cursor: pointer; flex: 1; }
.kb-count { font-size: 12px; }
.doc-list { padding: 6px 10px 8px 34px; display: flex; flex-direction: column; gap: 2px; }
.doc-check { display: flex; align-items: center; gap: 8px; padding: 4px 0; cursor: pointer; font-size: 12px; }
.doc-check:hover { color: var(--primary); }
.doc-check input { width: 14px; height: 14px; }
.warn { margin-top: 10px; padding: 9px 11px; background: #fff7e6; border: 1px solid #ffd591; border-radius: 8px; color: #a86a00; font-size: 12px; flex-shrink: 0; }
.field label { display: block; font-size: 13px; font-weight: 600; margin-bottom: 6px; }

.ask-card { flex-shrink: 0; }
.ask-grid { display: grid; grid-template-columns: minmax(220px, 360px) minmax(0, 1fr); gap: 10px 20px; align-items: start; }
.ask-main { min-width: 0; display: flex; flex-direction: column; gap: 8px; }
.ask-input { width: 100%; height: 36px; padding: 0 10px; font-size: 13px; box-sizing: border-box; }
.ask-btns { gap: 10px; }
.ask-btns button { min-width: 100px; }
.ask-side { min-width: 0; display: flex; flex-direction: column; gap: 8px; }
.params { display: flex; gap: 18px; margin-top: 0; flex-wrap: wrap; }
.params label { display: flex; align-items: center; gap: 7px; }
.params input[type=number] { width: 70px; padding: 6px 8px; }
.params .check input { width: 15px; }
.iface-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px 10px; align-items: center; }
.iface-grid label { display: flex; flex-direction: row; align-items: center; gap: 6px; min-width: 0; height: 36px; font-size: 13px; color: var(--muted); line-height: 1; white-space: nowrap; }
.iface-grid select { flex: 1 1 auto; width: 100%; min-width: 0; max-width: none; height: 36px; padding: 0 6px; font-size: 13px; box-sizing: border-box; }
.ask-side .params { gap: 6px 16px; }
.ask-side .params label { font-size: 12px; }
.ask-side .params input[type=number] { width: 62px; padding: 4px 6px; }

.result-card { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.result-card > .section-title { flex-shrink: 0; }
.result-scroll { flex: 1; min-height: 0; overflow-y: auto; padding-right: 4px; display: flex; flex-direction: column; }
.result-list { flex: 1 1 auto; display: flex; flex-direction: column; min-height: 0; }
.empty-center { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; }
.answer-box { margin-bottom: 12px; padding: 14px; background: linear-gradient(135deg,#f5f7ff,#faf5ff); border: 1px solid var(--line); border-radius: 12px; flex-shrink: 0; max-height: 180px; overflow: auto; }
.result-head { font-size: 14px; margin-bottom: 4px; flex-shrink: 0; }
.result { padding: 10px 0; border-bottom: 1px solid var(--line-soft); }
.result-list > .result { flex: 1 1 0; min-height: 150px; display: flex; flex-direction: column; }
.result-list > .result > .row { flex-shrink: 0; }
.result.clickable { cursor: pointer; padding: 10px 8px; margin: 0 -8px; border-radius: 9px; transition: background .15s; }
.result.clickable:hover, .result.clickable:focus-visible { background: var(--primary-soft); outline: none; }
.click-hint { font-size: 11px; font-weight: 400; color: var(--muted); margin-left: 8px; }
.result-head { display: flex; align-items: baseline; flex-wrap: wrap; }
.kb-tag { background: #f0eaff; color: #7048c8; }
.rr-meta { margin-bottom: 10px; padding: 8px 11px; border-radius: 9px; font-size: 12px; line-height: 1.55; }
.rr-meta.ok { background: #eefbf6; border: 1px solid #b8ecd8; color: #0e7a5f; }
.rr-meta.warn { background: #fff7e6; border: 1px solid #ffd591; color: #a86a00; }
.score-recall { background: #f2f3f8; color: #5b6478; }
.result pre { margin-top: 6px; margin-bottom: 0; flex: 1 1 auto; max-height: none; min-height: 48px; overflow: auto; }
.result-scroll > .hint, .result-scroll > .pager-mini { flex-shrink: 0; }
.pager-mini { display: flex; align-items: center; justify-content: center; gap: 14px; margin-top: 12px; }
.pager-mini button { padding: 5px 12px; font-size: 12px; }

.modal-mask { position: fixed; inset: 0; background: rgba(20,22,35,.5); display: flex; align-items: center; justify-content: center; z-index: 60; }
.modal { background: #fff; border-radius: 14px; padding: 22px; width: min(900px, 94vw); max-height: 90vh; overflow: auto; }
.preview-modal { padding: 20px; }
.modal-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.eval-modal { width: min(640px, 94vw); }
.ef-row { display: flex; flex-direction: column; gap: 6px; margin-bottom: 12px; }
.ef-l { font-size: 13px; font-weight: 600; }
.ef-row input, .ef-row select { padding: 8px 10px; font-size: 13px; border: 1px solid var(--line); border-radius: 8px; }
.ef-row .doc-picker { max-height: 180px; overflow: auto; border: 1px solid var(--line); border-radius: 8px; padding: 6px 8px; }
.ef-row .doc-opt { display: flex; align-items: center; gap: 8px; padding: 5px 4px; border-radius: 6px; cursor: pointer; font-size: 13px; }
.ef-row .doc-opt:hover { background: var(--line-soft); }
.ef-foot { gap: 8px; }
@media (max-width: 1100px) { .lab-columns { grid-template-columns: 1fr; height: auto; } .col-left { max-height: 420px; } .ask-grid { grid-template-columns: 1fr; } }

.hint-link { color: var(--primary); font-weight: 600; margin-left: 4px; }
</style>
