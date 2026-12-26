<template>
  <div class="mcp-wrap">
    <div class="card mcp-card">
      <div class="mc-head">
        <div class="hicon"><Globe :size="20" /></div>
        <div class="mc-head-text">
          <h3>
            MCP 访问白名单
            <span v-if="scope === 'global'" class="global-tag" title="接口响应 scope=global">全局生效</span>
            <span class="hot-tag"><Zap :size="11" /> 改完即时生效，无需重启</span>
          </h3>
          <p>
            MCP 端点 <code>{{ mcpPath }}</code> 会校验请求的 Host 头（防 DNS rebinding）：命中白名单才能建立会话，否则返回
            <code>421 Invalid Host header</code>。支持主机名 / 精确 IP 与 CIDR 网段，保存后立即对后续请求生效，不用重启服务。
          </p>
        </div>
      </div>

      <div class="mc-body">
        <!-- 内置 -->
        <div class="block">
          <div class="block-title">始终放行 <span class="muted">内置本机地址，不可移除</span></div>
          <div class="chips">
            <span v-for="h in builtinHosts" :key="h" class="chip fixed">{{ h }}</span>
          </div>
        </div>

        <!-- 额外主机 -->
        <div class="block">
          <div class="block-title">
            额外允许的主机 / 网段
            <span class="muted">填客户端访问 /mcp 时用的地址，如 192.168.1.50、192.168.1.0/24 或 kb.example.com</span>
          </div>
          <div class="add-row">
            <input
              v-model="newHost"
              placeholder="192.168.1.50、192.168.1.0/24 或 kb.example.com:8010"
              @keydown.enter.prevent="addHost"
            />
            <button class="ghost small" @click="addHost"><Plus :size="13" /> 添加</button>
          </div>
          <div v-if="hosts.length" class="chips">
            <span v-for="h in hosts" :key="h" class="chip" :class="{ cidr: h.includes('/') }">
              {{ h }} <button class="x" title="移除" @click="removeHost(h)">×</button>
            </span>
          </div>
          <div v-else class="empty">还没有额外主机，此时只有本机（127.0.0.1 / localhost / [::1]）能访问</div>

          <ul class="tips">
            <li>不写端口时按<b>任意端口</b>放行，保存后记为 <code>192.168.1.50:*</code>；只允许某个端口就写成 <code>192.168.1.50:8010</code>。</li>
            <li><b>支持 CIDR 网段</b>：<code>192.168.1.0/24</code> 放行整个网段的任意端口，<code>192.168.1.0/24:8010</code> 只放行该端口；IPv6 写 <code>fd00::/8</code>（指定端口用方括号：<code>[fd00::]/8:8010</code>）。</li>
            <li>网段只匹配 Host 头里是 IP 字面量的访问（如 <code>http://192.168.1.50:8010/mcp</code>）；用域名访问仍按主机名逐个填写。IPv6 主机用方括号：<code>[fe80::1]:8010</code>。</li>
          </ul>

          <div v-if="!overriddenHosts && envHosts.length" class="env-hint">
            当前沿用 .env 里的默认值（<code>MCP_ALLOWED_HOSTS</code>）：{{ envHosts.join('、') }}。保存后以页面上配置的为准。
          </div>
        </div>

        <!-- 保护开关 -->
        <div class="block">
          <div class="block-title">DNS rebinding 保护</div>
          <label class="switch-row">
            <input type="checkbox" v-model="disableDns" @change="markDirty" />
            <span class="switch" :class="{ on: disableDns }"></span>
            <span class="switch-text">
              <b>关闭保护（允许任意 Host 访问 /mcp）</b>
              <em>内网需要整段放开又不想逐个列主机时用；关闭后 Host 校验不再拦截，鉴权仍由 API Token 强制执行。</em>
            </span>
          </label>
          <div v-if="!overriddenDns && envDisableDns" class="env-hint">
            当前沿用 .env 里的默认值（<code>MCP_DISABLE_DNS_REBINDING=true</code>）。保存后以页面上配置的为准。
          </div>
        </div>

        <!-- 当前生效 -->
        <div class="block preview-block">
          <div class="block-title">当前生效</div>
          <div class="preview-line">
            <span class="state-tag" :class="disableDns ? 'off' : 'on'">
              {{ disableDns ? '保护已关闭 · 任意 Host 可访问' : '保护已开启 · 仅白名单 Host 可访问' }}
            </span>
          </div>
          <div class="chips">
            <span v-for="h in effectivePreview" :key="h" class="chip eff">{{ h }}</span>
          </div>
          <p class="warn-note">
            <Info :size="13" />
            说明：Host 头由客户端控制，本白名单只用于抵御浏览器型 DNS rebinding，不是访问控制手段；/mcp 的真正防线是 API Token 的文档权限与审计。
            若前面有 Nginx / Caddy，注意它是否改写 Host（<code>proxy_set_header Host $host</code> 才会把客户端 Host 传过来，此时白名单要填域名或网段地址）。
          </p>
        </div>
      </div>

      <div class="save-bar">
        <span v-if="dirty" class="dirty-tip">● 有未保存的修改</span>
        <span v-else class="saved-tip">✓ 已与运行配置一致</span>
        <div class="spacer"></div>
        <button class="ghost" :disabled="saving || !dirty" @click="load">放弃修改</button>
        <button class="primary" :disabled="saving || !dirty" @click="save">{{ saving ? '保存中…' : '保存并生效' }}</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { Globe, Zap, Plus, Info } from 'lucide-vue-next'
import { get, put, toast } from '../api'

const mcpPath = ref('/mcp')
const builtinHosts = ref([])
const hosts = ref([])
const disableDns = ref(false)
const envHosts = ref([])
const envDisableDns = ref(false)
const overriddenHosts = ref(false)
const overriddenDns = ref(false)
const scope = ref('')
const dirty = ref(false)
const saving = ref(false)
const newHost = ref('')

const effectivePreview = computed(() => {
  const out = [...builtinHosts.value]
  for (const h of hosts.value) {
    const norm = normalizeHost(h)
    if (norm && !out.includes(norm)) out.push(norm)
  }
  return out
})

/** 与后端 normalize_extra_hosts 口径一致的前端预览规整：CIDR 原样、主机无端口补 :* */
function normalizeHost(raw) {
  const v = String(raw || '').trim().toLowerCase()
  if (!v) return ''
  if (v.includes('/')) return v  // CIDR 网段：后端保存时已规整，不补端口
  if (v.startsWith('[')) {
    const end = v.indexOf(']')
    if (end < 0) return v
    return v.slice(end + 1) ? v : v + ':*'
  }
  return v.includes(':') ? v : v + ':*'
}

function apply(state) {
  mcpPath.value = state.mcp_path || '/mcp'
  builtinHosts.value = state.builtin_hosts || []
  hosts.value = [...(state.extra_hosts || [])]
  disableDns.value = !!state.disable_dns_rebinding
  envHosts.value = state.env_default?.extra_hosts || []
  envDisableDns.value = !!state.env_default?.disable_dns_rebinding
  overriddenHosts.value = !!state.overridden?.allowed_hosts
  overriddenDns.value = !!state.overridden?.disable_dns_rebinding
}

async function load() {
  try {
    const state = await get('/api/admin/mcp-access')
    apply(state)
    scope.value = state.scope || 'global'
    dirty.value = false
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  }
}
onMounted(load)

function markDirty() {
  dirty.value = true
}

function addHost() {
  const v = newHost.value.trim().toLowerCase()
  if (!v) return
  if (/:$/.test(v)) {
    toast('端口不能为空：要么写完整（如 192.168.1.50:8010），要么不写端口按任意端口放行', 'error')
    return
  }
  if (hosts.value.includes(v)) {
    toast('这台主机已在列表里', 'error')
    return
  }
  hosts.value = [...hosts.value, v]
  newHost.value = ''
  dirty.value = true
}

function removeHost(h) {
  hosts.value = hosts.value.filter(x => x !== h)
  dirty.value = true
}

async function save() {
  saving.value = true
  try {
    const r = await put('/api/admin/mcp-access', {
      allowed_hosts: hosts.value,
      disable_dns_rebinding: disableDns.value,
    })
    apply(r)
    dirty.value = false
    toast('已保存，新配置立即生效（无需重启）', 'success')
  } catch (e) {
    /* 校验失败（如非法 CIDR / 端口）由 api 层把后端原因弹出来 */
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.mcp-wrap { width: 100%; margin-top: 22px; }
.mcp-card { padding: 0; overflow: hidden; box-shadow: 0 2px 18px rgba(30,36,51,.05); }

.mc-head { display: flex; align-items: flex-start; gap: 14px; padding: 24px 26px 20px; background: linear-gradient(120deg, #f7f6ff 0%, #f4f5ff 48%, #fafbff 100%); border-bottom: 1px solid var(--line); }
.hicon { flex: 0 0 auto; width: 42px; height: 42px; border-radius: 12px; display: inline-flex; align-items: center; justify-content: center; background: linear-gradient(135deg, #6d5ef0, #8b7bf5); color: #fff; box-shadow: 0 5px 14px rgba(109,94,240,.28); }
.mc-head-text { min-width: 0; }
.mc-head h3 { margin: 2px 0 0; font-size: 17px; font-weight: 700; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.mc-head p { margin: 8px 0 0; font-size: 12.5px; color: var(--text-2); line-height: 1.7; max-width: 820px; }
.mc-head code, .tips code, .warn-note code, .env-hint code { font-size: 11.5px; background: var(--bg-2); padding: 1px 5px; border-radius: 4px; }
.global-tag { font-size: 10.5px; font-weight: 600; color: var(--primary); background: var(--primary-soft); border: 1px solid var(--primary-2); border-radius: 20px; padding: 2px 9px; }
.hot-tag { display: inline-flex; align-items: center; gap: 4px; font-size: 10.5px; font-weight: 600; color: #0f766e; background: #ecfdf5; border: 1px solid #a7f3d0; border-radius: 20px; padding: 2px 9px; }

.mc-body { padding: 20px 26px 8px; }
.block { padding-bottom: 18px; margin-bottom: 18px; border-bottom: 1px dashed var(--line); }
.block:last-child { border-bottom: none; }
.block-title { font-size: 13px; font-weight: 700; margin-bottom: 10px; display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.block-title .muted { font-weight: 400; font-size: 12px; color: var(--text-2); }

.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.chip { display: inline-flex; align-items: center; gap: 6px; font-size: 12.5px; padding: 4px 10px; border-radius: 8px; border: 1px solid var(--primary-2); background: var(--primary-soft); color: var(--primary); font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
.chip.fixed { border-color: var(--line); background: var(--bg-2); color: var(--text-2); }
.chip.eff { border-color: #a7f3d0; background: #ecfdf5; color: #0f766e; }
.chip .x { border: none; background: transparent; color: inherit; cursor: pointer; font-size: 14px; line-height: 1; padding: 0 0 0 2px; opacity: .65; }
.chip.cidr { border-color: #a7f3d0; background: #ecfdf5; color: #0f766e; }
.chip .x:hover { opacity: 1; }

.add-row { display: flex; gap: 8px; margin-bottom: 12px; max-width: 560px; }
.add-row input { flex: 1; padding: 8px 11px; border: 1px solid var(--line); border-radius: 8px; font-size: 13px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
.add-row input:focus { outline: none; border-color: var(--primary); box-shadow: 0 0 0 3px rgba(99,102,241,.12); }
.empty { font-size: 12.5px; color: var(--text-2); padding: 4px 0; }

.tips { margin: 12px 0 0; padding-left: 18px; font-size: 12px; color: var(--text-2); line-height: 1.9; }
.env-hint { margin-top: 12px; font-size: 12px; color: #92400e; background: #fffbeb; border: 1px solid #fde68a; border-radius: 8px; padding: 8px 11px; line-height: 1.7; }

.switch-row { display: flex; align-items: flex-start; gap: 10px; cursor: pointer; }
.switch-row input { position: absolute; opacity: 0; width: 0; height: 0; }
.switch { flex: 0 0 auto; width: 36px; height: 20px; border-radius: 10px; background: #cbd2e0; position: relative; transition: background .18s; margin-top: 2px; }
.switch::after { content: ''; position: absolute; top: 2px; left: 2px; width: 16px; height: 16px; border-radius: 50%; background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,.2); transition: transform .18s; }
.switch.on { background: #0f766e; box-shadow: 0 0 0 3px rgba(15,118,110,.12); }
.switch.on::after { transform: translateX(16px); }
.switch-text { display: flex; flex-direction: column; gap: 3px; }
.switch-text b { font-size: 13px; }
.switch-text em { font-style: normal; font-size: 12px; color: var(--text-2); line-height: 1.65; }

.preview-line { margin-bottom: 10px; }
.state-tag { display: inline-block; font-size: 12px; font-weight: 600; padding: 3px 10px; border-radius: 20px; }
.state-tag.on { color: #0f766e; background: #ecfdf5; border: 1px solid #a7f3d0; }
.state-tag.off { color: var(--danger); background: var(--danger-soft); border: 1px solid #f7c9cb; }
.warn-note { display: flex; gap: 6px; align-items: flex-start; margin: 12px 0 0; font-size: 12px; color: var(--text-2); line-height: 1.75; }
.warn-note svg { flex: 0 0 auto; margin-top: 3px; }

.save-bar { display: flex; align-items: center; gap: 10px; padding: 14px 26px; border-top: 1px solid var(--line); background: #fcfcff; }
.spacer { flex: 1; }
.dirty-tip { font-size: 12px; color: #b45309; }
.saved-tip { font-size: 12px; color: #0f766e; }
</style>
