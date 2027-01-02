<template>
  <div class="pm">
    <div class="pm-head">
      <div>
        <h3>{{ headTitle }}</h3>
        <p class="t2">{{ headDesc }}</p>
      </div>
      <button v-if="!readonly" class="primary" @click="openCreate">＋ 添加接口</button>
    </div>

    <div v-if="loading" class="empty-line">加载中…</div>
    <div v-else-if="!list.length" class="card empty">
      <div class="emoji">{{ icon }}</div>
      <div>还没有接口，点击右上角「添加接口」创建吧</div>
    </div>

    <div v-else class="pm-grid" :class="{ refreshing }">
      <div v-for="p in list" :key="p.id" class="pm-card" :class="[cardCls, { default: p.is_default, 'is-vision': isOcr && p.engine === 'vision' }]">
        <div class="pm-headrow">
          <div class="pm-icon">{{ icon }}</div>
          <div class="pm-ident">
            <span class="pm-name" :title="p.name">{{ p.name }}</span>
            <span class="pm-sub">{{ isEmb ? '向量化接口' : kindLabel }}</span>
            <div class="pm-badges">
              <span v-if="p.is_default" class="badge default">★ 默认接口</span>
              <span v-if="!isEmb && !p.enabled" class="badge off">已停用</span>
              <span v-if="isOcr && p.engine === 'local' && !localAvailable" class="badge off">当前镜像不支持本地引擎</span>
              <span v-else-if="isOcr && p.engine === 'local' && p.model_id && !isModelInstalled(p.model_id)" class="badge off">模型未下载</span>
            </div>
          </div>
          <div v-if="!readonly" class="pm-tools">
            <button class="icon-btn" @click="openEdit(p)" title="编辑接口">✎</button>
            <button class="icon-btn danger" @click="removeProfile(p)" title="删除接口">🗑</button>
          </div>
        </div>
        <div class="pm-url" :title="isOcr && p.engine === 'local' ? modelName(p.model_id) : p.base_url">
          <span class="globe">{{ isOcr && p.engine === 'local' ? '💻' : '🌐' }}</span>
          <span class="txt">{{ isOcr && p.engine === 'local' ? ('本地引擎 · ' + modelName(p.model_id)) : p.base_url }}</span>
        </div>
        <div v-if="isOcr" class="pm-stats">
          <div class="pm-stat">
            <span class="k">引擎</span>
            <span class="v">{{ p.engine === 'vision' ? '远程视觉' : (p.options && p.options.device === 'gpu' ? '本地 GPU' : '本地 CPU') }}</span>
          </div>
          <div class="pm-stat">
            <span class="k">模型</span>
            <span class="v" :title="p.engine === 'vision' ? p.model : p.model_id">{{ p.engine === 'vision' ? (p.model || '—') : modelName(p.model_id) }}</span>
          </div>
          <div class="pm-stat">
            <span class="k">状态</span>
            <span class="v" :class="p.enabled ? 'ok' : 'warn'">{{ p.enabled ? '启用' : '停用' }}</span>
          </div>
        </div>
        <div v-else class="pm-stats">
          <div class="pm-stat">
            <span class="k">模型</span>
            <span class="v" :title="p.model || modelPlaceholder">{{ p.model || modelPlaceholder }}</span>
          </div>
          <div v-if="isEmb" class="pm-stat">
            <span class="k">维度</span>
            <span class="v">{{ p.dimensions || '自动' }}</span>
          </div>
          <div v-else class="pm-stat">
            <span class="k">超时</span>
            <span class="v">{{ p.timeout || '—' }}s</span>
          </div>
          <div class="pm-stat">
            <span class="k">{{ isEmb ? '密钥' : '状态' }}</span>
            <span v-if="isEmb" class="v" :class="p.api_key_set ? 'ok' : 'warn'">{{ p.api_key_set ? '已配置' : '无' }}</span>
            <span v-else class="v" :class="p.enabled ? 'ok' : 'warn'">{{ p.enabled ? '启用' : '停用' }}</span>
          </div>
        </div>
        <div v-if="testResult && testResult.id === p.id" class="test-line" :class="testResult.ok ? 'ok' : 'bad'">
          <span>{{ testResult.ok ? '✓' : '✗' }}</span><span>{{ testResult.message }}</span>
        </div>
        <div class="pm-foot">
          <button v-if="!readonly && !p.is_default" class="ghost act-btn" @click="setDefault(p)">设默认</button>
          <button v-if="!readonly" class="ghost act-btn" @click="testProfile(p)" :disabled="testingId === p.id">{{ testingId === p.id ? '测试中…' : '🧪 测试' }}</button>
          <span class="spacer"></span>
        </div>
      </div>
    </div>

    <!-- 新增 / 编辑弹窗 -->
    <div v-if="modal" class="modal-mask" @click.self="closeModal">
      <div class="modal">
        <div class="modal-head">
          <h3>{{ editing ? '编辑' : '添加' }}{{ kindLabel }}</h3>
          <button class="ghost small" @click="closeModal">✕</button>
        </div>
        <div class="modal-body">
          <div class="field">
            <label>名称</label>
            <input v-model="draft.name" placeholder="例如：本地 m3e / 通义千问" />
          </div>
          <template v-if="isOcr">
            <div class="field full">
              <label>引擎类型</label>
              <div class="engine-seg">
                <button type="button" :class="{ on: draft.engine === 'local' }" :disabled="!localAvailable" :title="localAvailable ? '' : localRuntime.reason" @click="draft.engine = 'local'">💻 本地引擎（离线）</button>
                <button type="button" :class="{ on: draft.engine === 'vision' }" @click="draft.engine = 'vision'">☁ 远程视觉接口</button>
              </div>
              <div v-if="!localAvailable" class="hint-line" style="margin-top:6px">
                当前镜像为精简版（slim），不含本地 OCR 推理组件，仅支持 ☁ 远程视觉接口；需要离线本地识别请换用完整版镜像
                <code>zhujiuhong/kb-mini:latest</code>。
              </div>
            </div>
            <div v-if="draft.engine === 'local'" class="field full">
              <label>本地 OCR 模型（镜像不内置，选中后需下载到本机）</label>
              <select v-model="draft.model_id" class="ocr-select">
                <option value="" disabled>请选择模型…</option>
                <option v-for="m in catalog" :key="m.id" :value="m.id">
                  {{ m.name }} · {{ fmtSize(m.total_size) }}{{ m.state === 'installed' ? ' · 已安装' : (m.state === 'downloading' || m.state === 'cancelling' ? ' · 下载中' : (m.state === 'failed' ? ' · 下载失败' : '')) }}
                </option>
              </select>
            </div>
            <div v-if="draft.engine === 'local' && selectedModel" class="field full ocr-mbox">
              <div class="ocr-mdesc">{{ selectedModel.desc }}</div>
              <div class="ocr-mmeta">语言：{{ (selectedModel.langs || []).join(' / ') }} · 合计 {{ fmtSize(selectedModel.total_size) }}（{{ selectedModel.files_count }} 个文件）</div>
              <div v-if="selectedModel.state === 'installed'" class="ocr-line ok">
                <span>✓ 模型已安装（{{ fmtSize(selectedModel.installed_size || selectedModel.total_size) }}）</span>
                <button type="button" class="ghost small" @click="removeModel(selectedModel)">卸载</button>
              </div>
              <div v-else-if="selectedModel.state === 'downloading' || selectedModel.state === 'cancelling'" class="ocr-dl">
                <div class="progress-track"><div class="progress-fill" :style="{ width: (selectedModel.progress?.percent || 0) + '%' }"></div></div>
                <div class="ocr-dl-meta">
                  <span>{{ selectedModel.state === 'cancelling' ? '正在取消…' : (selectedModel.progress?.phase === 'verifying' ? '校验文件…' : (Math.round(selectedModel.progress?.percent || 0) + '%')) }}</span>
                  <span v-if="selectedModel.state === 'downloading' && selectedModel.progress?.speed">{{ fmtSpeed(selectedModel.progress.speed) }}<template v-if="selectedModel.progress.eta"> · 剩余 {{ fmtEta(selectedModel.progress.eta) }}</template></span>
                  <span class="spacer"></span>
                  <button type="button" class="ghost small" :disabled="selectedModel.state === 'cancelling'" @click="cancelDownload(selectedModel)">取消下载</button>
                </div>
              </div>
              <div v-else class="ocr-dl">
                <button type="button" class="primary small" @click="startDownload(selectedModel)">⬇ 下载模型（{{ fmtSize(selectedModel.total_size) }}）</button>
                <div v-if="selectedModel.state === 'failed'" class="ocr-err">下载失败：{{ selectedModel.error || '未知错误' }}</div>
                <div v-else class="hint-line">模型文件保存在 data/models/ocr/，下载一次即可复用，不随镜像分发。</div>
              </div>
            </div>
          </template>
          <div v-if="!isOcr || draft.engine === 'vision'" class="field full">
            <label>接口地址（{{ isRerank ? '指向 /rerank 或服务根地址' : (isOcr ? 'OpenAI 兼容，指向 /v1' : 'OpenAI 兼容，指向 /v1') }}）</label>
            <div class="input-with-btn">
              <input v-model="draft.base_url" placeholder="http://<host>:8000/v1" />
              <button type="button" class="ghost" @click="fetchModels" :disabled="fetching">{{ fetching ? '获取中…' : '获取模型' }}</button>
            </div>
          </div>
          <div v-if="!isOcr || draft.engine === 'vision'" class="field">
            <label>{{ isOcr ? '视觉模型名称' : '模型名称' }}</label>
            <div ref="pickerEl" class="model-picker" :class="{ open: modelOpen }">
              <input
                v-model="draft.model"
                :placeholder="isEmb ? '留空自动探测' : (isRerank ? '例如 bge-reranker-v2-m3（部分服务可留空）' : (isOcr ? '例如 qwen-vl-max / glm-4v' : '例如 qwen-plus'))"
                autocomplete="off"
                @focus="onModelFocus"
                @input="onModelInput"
                @keydown.down.prevent="moveModelSel(1)"
                @keydown.up.prevent="moveModelSel(-1)"
                @keydown.enter.prevent="onModelEnter"
                @keydown.esc="modelOpen = false"
              />
              <button v-if="models.length" type="button" class="model-caret" :title="modelOpen ? '收起模型列表' : '展开已获取的模型'" @click="toggleModelList">
                <span class="caret">▾</span>
              </button>
              <div v-if="modelOpen && filteredModels.length" class="model-dropdown">
                <div class="model-drop-head">
                  <span>{{ noModelMatch ? '无匹配 · 显示全部' : `已获取 ${models.length} 个模型` }}</span>
                  <span v-if="models.length > 1" class="model-drop-tip">↑↓ 选择 · Enter 填入</span>
                </div>
                <div class="model-drop-list">
                  <button v-for="(m, i) in filteredModels" :key="m" type="button" class="model-option"
                    :class="{ active: i === modelActive, chosen: draft.model === m }"
                    @mousedown.prevent="pickModel(m)" @mouseenter="modelActive = i">
                    <span class="model-dot"></span>
                    <span class="model-name" :title="m">{{ m }}</span>
                    <span v-if="draft.model === m" class="model-check">✓</span>
                  </button>
                </div>
              </div>
            </div>
          </div>
          <div v-if="isEmb" class="field">
            <label>向量维度</label>
            <input v-model.number="draft.dimensions" type="number" min="0" placeholder="0 = 自动探测" />
          </div>
          <div v-if="!isOcr || draft.engine === 'vision'" class="field full">
            <label>API Key（{{ editing ? '留空保持不变' : '无认证可留空' }}）</label>
            <input v-model="draft.api_key" type="password" :placeholder="editing && draft.api_key_set ? '已配置，留空不修改' : '无认证服务留空即可'" />
          </div>
          <template v-if="isEmb">
            <div class="field"><label>批量大小</label><input v-model.number="draft.batch_size" type="number" min="1" /></div>
            <div class="field"><label>超时（秒）</label><input v-model.number="draft.timeout" type="number" min="1" /></div>
          </template>
          <template v-else-if="isOcr">
            <div v-if="draft.engine === 'local'" class="field full">
              <label>推理设备</label>
              <div class="engine-seg">
                <button type="button" :class="{ on: draft.options.device !== 'gpu' }" @click="draft.options.device = 'cpu'">🖥 CPU</button>
                <button type="button" :class="{ on: draft.options.device === 'gpu' }" @click="draft.options.device = 'gpu'">⚡ GPU（CUDA）</button>
              </div>
              <div class="hint-line" style="margin-top:6px">GPU 需要 NVIDIA 显卡与 CUDA 环境；未检测到可用 GPU 时自动回退 CPU。</div>
              <div v-if="draft.options.device === 'gpu'" class="ocr-gpu">
                <span v-if="gpuChecking" class="hint-line">正在检查本机 GPU 环境…</span>
                <button v-else type="button" class="secondary small" @click="checkGpu(true)">重新检查</button>
                <span class="hint-line">切到 GPU 时自动体检本机环境；不满足会提示要装什么、怎么配</span>
              </div>
            </div>
            <div v-if="draft.engine === 'local' && draft.options.device === 'gpu' && gpuReport" class="field full">
              <div class="ocr-gpu-panel" :class="{ ok: gpuReport.ready }">
                <div class="ocr-gpu-sum">{{ gpuReport.summary }}</div>
                <div v-for="(d, i) in (gpuReport.details || [])" :key="'d' + i" class="ocr-gpu-detail">{{ d }}</div>

                <!-- 重启生效：刚自动装完 / 刚点了移除，重启后端一次才生效 -->
                <div v-if="gpuRestarting" class="gpu-auto-progress">
                  <span class="gpu-spin" aria-hidden="true"></span>
                  <div class="gpu-auto-body">
                    <div class="gpu-auto-stage">服务正在重启，等待重新连上…</div>
                    <div class="gpu-auto-hint">一般几秒到十几秒，页面会自动重新检查 GPU 环境</div>
                  </div>
                </div>
                <div v-else-if="gpuPendingRestart" class="gpu-auto-done">
                  <div class="gpu-auto-ok">{{ gpuPendingText }}</div>
                  <div class="gpu-auto-actions">
                    <button type="button" class="primary small" @click="restartForGpu">重启服务并生效</button>
                    <span class="gpu-auto-hint">只重启后端程序，知识库、接口配置与数据都不受影响</span>
                  </div>
                </div>

                <!-- 自动安装：环境不满足（没驱动 / 驱动太旧 / 容器没映射 GPU）时不给按钮，只留手动步骤 -->
                <template v-else-if="gpuReport.auto_install && gpuReport.auto_install.possible">
                  <div v-if="gpuInstalling" class="gpu-auto-progress">
                    <span class="gpu-spin" aria-hidden="true"></span>
                    <div class="gpu-auto-body">
                      <div class="gpu-auto-stage">正在自动安装 GPU 组件…（已用时 {{ gpuElapsed }} 秒）</div>
                      <div class="gpu-auto-step">{{ gpuInstall.step || '准备中…' }}</div>
                      <div v-if="gpuProgressText" class="gpu-auto-stat">{{ gpuProgressText }}</div>
                      <div class="gpu-auto-hint">下载约 1~2 GB，一般要几分钟{{ gpuInstall.mirror ? '（当前源：' + gpuInstall.mirror + '）' : '' }}；卡住可取消重来，也可以关掉弹窗，回来再看进度</div>
                    </div>
                    <button type="button" class="secondary small gpu-cancel-btn" :disabled="gpuCancelling" @click="cancelGpuInstall">{{ gpuCancelling ? '正在取消…' : '取消安装' }}</button>
                  </div>
                  <div v-else class="gpu-auto">
                    <div class="gpu-auto-actions">
                      <button type="button" class="primary small" @click="startGpuInstall">⚡ 自动安装 GPU 组件</button>
                      <span class="gpu-auto-hint">自动下载 onnxruntime-gpu{{ gpuNeedExtras ? ' 与 CUDA / cuDNN 运行库' : '' }}（约 1~2 GB）装到数据目录，装完重启服务生效；失败会显示原因，再按下面步骤手动安装</span>
                    </div>
                    <div v-if="gpuInstall && gpuInstall.state === 'cancelled'" class="gpu-auto-hint">上次自动安装已取消，需要的话可重新点「自动安装 GPU 组件」。</div>
                    <div v-if="gpuInstall && gpuInstall.state === 'failed'" class="gpu-auto-fail">
                      <div class="gpu-auto-err">✗ 自动安装失败：{{ gpuInstall.error }}</div>
                      <div v-if="(gpuInstall.tail || []).length" class="gpu-auto-tail">
                        <div v-for="(l, i) in gpuInstall.tail" :key="i">{{ l }}</div>
                      </div>
                      <div class="gpu-auto-hint">可以点「自动安装 GPU 组件」重试；还是失败就照下面的步骤手动安装（排查时可把上面最后几行输出发出来）</div>
                    </div>
                  </div>
                </template>
                <div v-else-if="!gpuReport.ready && gpuReport.auto_install && gpuReport.auto_install.reason" class="gpu-auto-hint">
                  无法自动安装：{{ gpuReport.auto_install.reason }}
                </div>

                <template v-if="showManualSteps">
                  <div v-if="!gpuReport.ready && gpuReport.auto_install && gpuReport.auto_install.possible" class="gpu-manual-title">或者手动安装：</div>
                  <div v-for="(s, i) in (gpuReport.steps || [])" :key="'s' + i" class="ocr-gpu-step">
                    <div v-if="s.cmd" class="ocr-gpu-tip">{{ s.text }}</div>
                    <div v-if="s.cmd" class="ocr-gpu-cmd" @click="copyCmd(s.cmd)" title="点击复制">{{ s.cmd }}</div>
                    <div v-else class="ocr-gpu-tip">{{ s.text }}</div>
                  </div>
                </template>
              </div>
              <div v-if="gpuAutoInstalled && !gpuInstalling && !gpuRestarting" class="gpu-auto-remove">
                <span class="hint-line">GPU 组件来自数据目录的自动安装（{{ gpuAutoInfo.size_mb }} MB）</span>
                <button type="button" class="gpu-remove-btn" @click="removeAutoGpu">移除自动安装的组件</button>
              </div>
            </div>
            <div v-if="draft.engine === 'local' && draft.options.device !== 'gpu'" class="field"><label>CPU 线程数（1~32）</label><input v-model.number="draft.options.threads" type="number" min="1" max="32" /></div>
            <div v-else class="field"><label>超时（秒）</label><input v-model.number="draft.timeout" type="number" min="1" /></div>
            <template v-if="draft.engine === 'local'">
              <div class="field"><label>扫描页渲染 DPI（72~400）</label><input v-model.number="draft.options.dpi" type="number" min="72" max="400" /></div>
              <div class="field"><label>文字置信度下限（0~1）</label><input v-model.number="draft.options.text_score" type="number" min="0" max="1" step="0.05" /></div>
              <div class="field"><label>小字检测基准（320~2048）</label><input v-model.number="draft.options.det_limit_side" type="number" min="320" max="2048" step="32" /></div>
              <div class="field"><label class="toggle"><input v-model="draft.options.layout" type="checkbox" /> 还原缩进版面</label></div>
            </template>
            <div class="field"><label class="toggle"><input v-model="draft.enabled" type="checkbox" /> 启用</label></div>
          </template>
          <template v-else>
            <div class="field"><label>超时（秒）</label><input v-model.number="draft.timeout" type="number" min="1" /></div>
            <div class="field"><label class="toggle"><input v-model="draft.enabled" type="checkbox" /> 启用</label></div>
          </template>
          <div class="field full"><label class="toggle"><input v-model="draft.is_default" type="checkbox" /> 设为默认接口</label></div>
          <div v-if="isRerank" class="field full hint-line">支持 OpenAI 风格 /rerank 接口，兼容 Jina、Cohere、SiliconFlow、Xinference、vLLM、TEI 等服务的响应格式；未配置或调用失败时自动回退粗排，不影响检索与问答。</div>
          <div v-if="isOcr && draft.engine === 'local'" class="field full hint-line">本地引擎离线识别，不联网、无调用费用；CPU 模式适合无独显的 NAS（如 N100），有 NVIDIA 显卡可选 GPU 加速。模型权重按需下载（存 data/models/ocr/），可随时卸载，镜像本身不含模型。可调项：渲染 DPI 只影响扫描版 PDF（默认 200，越高越清晰也越慢）；置信度下限默认 0.5，调高会丢掉模糊的噪点行；小字检测基准默认 736，调大能检出更小的字但更耗 CPU；还原缩进版面用于代码/配置类截图保留层级。新参数在下次入库 / 重建时生效。</div>
          <div v-if="isOcr && draft.engine === 'vision'" class="field full hint-line">远程视觉接口需填写支持图片输入的多模态模型（如 qwen-vl-max、glm-4v、gpt-4o）；图片会发送到该接口，请注意文档隐私。</div>
          <div v-if="fetchMsg" class="field full" :class="fetchOk ? 'ok-text' : 'warn-text-inline'">{{ fetchMsg }}</div>
        </div>
        <div class="modal-actions">
          <button class="secondary" @click="closeModal">取消</button>
          <button class="primary" @click="saveProfile" :disabled="saving">{{ saving ? '保存中…' : '保存' }}</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { get, post, put, del, askConfirm, toast } from '../api'

const props = defineProps({
  kind: { type: String, required: true },
  teamId: { type: [Number, String], default: null },   // 传入则为团队共享接口
  readonly: { type: Boolean, default: false },          // 只读展示（非团队管理者）
})
const isEmb = computed(() => props.kind === 'embedding')
const isRerank = computed(() => props.kind === 'rerank')
const isOcr = computed(() => props.kind === 'ocr')
const isTeam = computed(() => props.teamId !== null && props.teamId !== undefined && props.teamId !== '')
const kindLabel = computed(() => isEmb.value ? '向量化接口' : (isRerank.value ? '重排序接口' : (isOcr.value ? 'OCR 接口' : '问答接口')))
const icon = computed(() => isEmb.value ? '🧠' : (isRerank.value ? '🎯' : (isOcr.value ? '🔍' : '💬')))
const cardCls = computed(() => isEmb.value ? 'is-emb' : (isRerank.value ? 'is-rerank' : (isOcr.value ? 'is-ocr' : 'is-qa')))
const headTitle = computed(() => `${icon.value} ${isEmb.value ? '向量化接口' : (isRerank.value ? '重排序接口' : (isOcr.value ? 'OCR 识别接口' : '问答服务接口'))}`)
const modelPlaceholder = computed(() => isEmb.value ? '自动探测' : '—')
const headDesc = computed(() => {
  if (isOcr.value) {
    if (!localAvailable.value) {
      return isTeam.value
        ? '团队共享接口：当前为精简版（slim）镜像，不含本地 OCR 引擎，仅支持远程视觉接口；团队知识库导入扫描件 / 图片时默认使用标记的团队 OCR 接口。'
        : '当前为精简版（slim）镜像，不含本地 OCR 引擎，仅支持远程视觉接口（图片会发送到所填接口识别）。未配置任何启用的 OCR 接口时，OCR 不生效。'
    }
    return isTeam.value
      ? '团队共享接口：团队知识库导入扫描件 / 图片时，默认使用标记的团队 OCR 接口。'
      : '扫描件与图片识别默认使用标记的接口：本地引擎离线免费（首次需下载模型），远程视觉接口效果更强。未配置任何启用的 OCR 接口时，OCR 不生效。'
  }
  if (isTeam.value) {
    if (isEmb.value) return '团队共享接口：团队知识库只能绑定本团队的向量化接口，删除前需先改绑引用它的知识库。'
    if (isRerank.value) return '团队共享接口：团队知识库检索默认使用标记的团队重排序接口；未配置时自动回退粗排。'
    return '团队共享接口：团队知识库问答默认使用标记的团队问答接口。'
  }
  if (isEmb.value) return '知识库绑定其中一个接口；删除前需先改绑引用它的知识库。'
  if (isRerank.value) return '检索时可开启重排序：先粗排召回候选片段，再用重排序接口精排取 Top-K。未配置或调用失败时自动回退粗排，不影响检索与问答。'
  return '问答接口用于测试问答，默认使用标记的接口。'
})
const base = computed(() => isTeam.value ? `/api/teams/${props.teamId}/profiles/${props.kind}` : `/api/profiles/${props.kind}`)

const list = ref([])
const loading = ref(true)
const refreshing = ref(false)
const modal = ref(false)
const editing = ref(false)
const saving = ref(false)
const testingId = ref(null)
const testResult = ref(null)
const models = ref([])
const fetching = ref(false)
const fetchMsg = ref('')
const fetchOk = ref(false)
const pickerEl = ref(null)
const modelOpen = ref(false)
const modelActive = ref(0)
const matchedModels = computed(() => {
  const q = (draft.value.model || '').trim().toLowerCase()
  if (!q || models.value.some(m => m === draft.value.model)) return models.value
  return models.value.filter(m => m.toLowerCase().includes(q))
})
const noModelMatch = computed(() => matchedModels.value.length === 0 && models.value.length > 0)
// 手输内容没有匹配项时回退显示全部已获取模型，避免下拉突然消失、随时可改选
const filteredModels = computed(() => matchedModels.value.length ? matchedModels.value : models.value)

function onDocClick(e) {
  if (pickerEl.value && !pickerEl.value.contains(e.target)) modelOpen.value = false
}
onMounted(() => document.addEventListener('click', onDocClick))
onBeforeUnmount(() => { document.removeEventListener('click', onDocClick); stopPolling(); stopGpuPoll() })

function onModelFocus() { if (models.value.length) modelOpen.value = true }
function onModelInput() { modelActive.value = 0; modelOpen.value = models.value.length > 0 }
function toggleModelList() { modelOpen.value = !modelOpen.value; modelActive.value = 0 }
function moveModelSel(delta) {
  if (!modelOpen.value) { modelOpen.value = true; modelActive.value = 0; return }
  const n = filteredModels.value.length
  if (n) modelActive.value = (modelActive.value + delta + n) % n
}
function onModelEnter() {
  if (modelOpen.value && filteredModels.value[modelActive.value]) pickModel(filteredModels.value[modelActive.value])
}
function pickModel(m) {
  draft.value.model = m
  modelOpen.value = false
}

// 当前镜像是否具备本地 OCR 推理能力：精简版（slim）镜像不含 rapidocr / onnxruntime，仅支持远程视觉接口
const localRuntime = ref({ available: true, reason: '' })
const localAvailable = computed(() => localRuntime.value?.available !== false)

function emptyDraft() {
  if (isEmb.value) {
    return { name: '', base_url: '', api_key: '', model: '', dimensions: 0, batch_size: 32, timeout: 30, enabled: true, is_default: false, api_key_set: false }
  }
  if (isOcr.value) {
    return { name: '', engine: localAvailable.value ? 'local' : 'vision', model_id: '', base_url: '', api_key: '', model: '', timeout: 60, enabled: true, is_default: false, api_key_set: false, options: { threads: 3, device: 'cpu', dpi: 200, text_score: 0.5, det_limit_side: 736, layout: true } }
  }
  return { name: '', base_url: '', api_key: '', model: '', timeout: isRerank.value ? 15 : 60, enabled: true, is_default: false, api_key_set: false }
}
const draft = ref(emptyDraft())

// 以 base（个人 / 某团队 × 类型）为键缓存已拉到的列表：来回切团队时先用缓存立刻展示，再后台静默刷新，
// 既不会闪白/整块重绘，也不会把上一个范围的接口错显示到当前范围。
const cache = new Map() // base -> list
let reqSeq = 0

async function load() {
  const target = base.value
  const seq = ++reqSeq
  const cached = cache.get(target)
  if (cached) {
    list.value = cached
    loading.value = false
    refreshing.value = true
  } else {
    list.value = []
    loading.value = true
    refreshing.value = false
  }
  try {
    const data = await get(target)
    if (seq !== reqSeq || base.value !== target) return   // 已切走，丢弃过期响应
    const arr = Array.isArray(data) ? data : []
    list.value = arr
    cache.set(target, arr)
  } catch {
    if (seq !== reqSeq || base.value !== target) return
    if (!cached) list.value = []
  } finally {
    if (seq === reqSeq) { loading.value = false; refreshing.value = false }
  }
}
// base 随团队 / 类型变化时重新拉取（团队无接口时不会残留上一次/个人的列表）
watch(base, () => {
  testResult.value = null
  load()
}, { immediate: true })

function openCreate() {
  if (props.readonly) return
  editing.value = false
  draft.value = emptyDraft()
  models.value = []
  modelOpen.value = false
  modelActive.value = 0
  fetchMsg.value = ''
  gpuReport.value = null
  gpuInstall.value = null
  gpuPendingRemove.value = false
  stopGpuPoll()
  if (isOcr.value) loadCatalog()
  modal.value = true
}
function openEdit(p) {
  if (props.readonly) return
  editing.value = true
  draft.value = { ...emptyDraft(), ...p }
  models.value = []
  modelOpen.value = false
  modelActive.value = 0
  fetchMsg.value = ''
  gpuReport.value = null
  gpuInstall.value = null
  gpuPendingRemove.value = false
  stopGpuPoll()
  if (isOcr.value) {
    const optDef = { threads: 3, device: 'cpu', dpi: 200, text_score: 0.5, det_limit_side: 736, layout: true }
    if (!draft.value.options || typeof draft.value.options !== 'object') draft.value.options = { ...optDef }
    else draft.value.options = { ...optDef, ...draft.value.options }
    if (!draft.value.engine) draft.value.engine = localAvailable.value ? 'local' : 'vision'
    loadCatalog()
  }
  modal.value = true
}
function closeModal() { modal.value = false; modelOpen.value = false; stopGpuPoll() }

async function fetchModels() {
  fetching.value = true
  fetchMsg.value = ''
  try {
    const r = await post(`${base.value}/models`, {
      base_url: draft.value.base_url || '', api_key: draft.value.api_key || '', model: draft.value.model || '',
    }, { silent: true })
    if (r.ok && r.models?.length) {
      models.value = r.models
      fetchOk.value = true
      modelActive.value = 0
      modelOpen.value = true
      fetchMsg.value = `✓ 已获取 ${r.models.length} 个模型，可在上方下拉中选择或直接手动填写`
    } else {
      models.value = []
      modelOpen.value = false
      fetchOk.value = false
      fetchMsg.value = '获取失败，请手动填写' + (r.error ? `（${r.error}）` : '')
    }
  } catch {
    models.value = []; modelOpen.value = false; fetchOk.value = false; fetchMsg.value = '获取失败，请手动填写'
  } finally { fetching.value = false }
}

async function saveProfile() {
  if (!draft.value.name?.trim()) { toast('请填写名称', 'error'); return }
  if (isOcr.value) {
    if (draft.value.engine === 'local') {
      if (!localAvailable.value) {
        toast('当前镜像为精简版（slim），不含本地 OCR 组件，请改用远程视觉接口', 'error'); return
      }
      if (!draft.value.model_id) { toast('请选择本地 OCR 模型', 'error'); return }
    } else if (!draft.value.base_url?.trim() || !draft.value.model?.trim()) {
      toast('远程视觉接口需填写接口地址与模型名称', 'error'); return
    }
  } else if (!draft.value.base_url?.trim()) {
    toast('请填写名称与接口地址', 'error'); return
  }
  saving.value = true
  try {
    const payload = { ...draft.value }
    delete payload.api_key_set
    if (isOcr.value) {
      const o = draft.value.options || {}
      payload.options = {
        threads: Number(o.threads || 3), device: o.device === 'gpu' ? 'gpu' : 'cpu',
        dpi: Number(o.dpi || 200), text_score: Number(o.text_score ?? 0.5),
        det_limit_side: Number(o.det_limit_side || 736), layout: o.layout !== false,
      }
    }
    if (editing.value) await put(`${base.value}/${draft.value.id}`, payload)
    else await post(base.value, payload)
    toast('已保存', 'success')
    modal.value = false
    await load()
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  } finally { saving.value = false }
}

async function setDefault(p) {
  try { await post(`${base.value}/${p.id}/default`); toast('已设为默认', 'success'); await load() }
  catch (e) { /* 失败原因已由 api 层统一提示（含标题） */ }
}

async function removeProfile(p) {
  const ok = await askConfirm(`确定删除接口「${p.name}」？`, '删除接口', '确认删除', true)
  if (!ok) return
  try { await del(`${base.value}/${p.id}`); toast('已删除', 'success'); await load() }
  catch (e) {
    // 后端 detail 已带具体知识库名称，api.js 会 toast；这里不重复提示
  }
}

async function testProfile(p) {
  testingId.value = p.id
  testResult.value = null
  try {
    const r = await post(`${base.value}/test`, { profile_id: p.id }, { silent: true })
    testResult.value = { id: p.id, ok: r.ok, message: r.message }
  } catch (e) {
    testResult.value = { id: p.id, ok: false, message: e.message || '请求失败' }
  } finally { testingId.value = null }
}

// ===== OCR 本地模型清单与下载（仅 OCR 类型使用） =====
const catalog = ref([])
let pollTimer = null
const catalogMap = computed(() => Object.fromEntries(catalog.value.map(m => [m.id, m])))
const selectedModel = computed(() => catalog.value.find(m => m.id === draft.value.model_id) || null)

function syncPoll(tick) {
  const busy = catalog.value.some(m => m.state === 'downloading' || m.state === 'cancelling')
  if (busy && !pollTimer) pollTimer = setInterval(tick, 900)
  if (!busy && pollTimer) { clearInterval(pollTimer); pollTimer = null }
}
async function loadCatalog() {
  if (!isOcr.value) return
  try {
    const r = await get('/api/ocr/models', { silent: true })
    catalog.value = Array.isArray(r) ? r : (r.items || [])
    if (r && !Array.isArray(r) && r.local_runtime) localRuntime.value = r.local_runtime
    // 精简版镜像：首次拉清单才知道没有本地引擎，新建弹窗若还停在 local 就自动切到远程视觉
    if (!localAvailable.value && modal.value && !editing.value && draft.value.engine === 'local') {
      draft.value.engine = 'vision'
    }
  } catch { /* 静默：清单拉取失败不阻塞接口编辑 */ }
  syncPoll(loadCatalog)
}
function stopPolling() { if (pollTimer) { clearInterval(pollTimer); pollTimer = null } }

// ===== GPU 环境检查（仅 OCR 本地引擎选 GPU 时使用） =====
const gpuChecking = ref(false)
const gpuReport = ref(null)
// 自动安装的 GPU 组件（onnxruntime-gpu + CUDA/cuDNN 运行库 → 数据目录 gpu_libs，重启后端生效）
const gpuInstall = ref(null)
const gpuRestarting = ref(false)
const gpuPendingRemove = ref(false)
const gpuCancelling = ref(false)
let gpuPollTimer = null

const gpuInstalling = computed(() => gpuInstall.value?.state === 'running')
// 下载进度：已下载大小 + 速度（后端按 pip 临时目录体积估算，装完/终态时不显示）
const gpuProgressText = computed(() => {
  const mb = Number(gpuInstall.value?.downloaded_mb || 0)
  if (!gpuInstalling.value || mb <= 0) return ''
  const sp = Number(gpuInstall.value?.speed_mbps || 0)
  const txt = mb >= 100 ? mb.toFixed(0) : mb.toFixed(1)
  return `已下载 ${txt} MB` + (sp > 0 ? ` · 约 ${sp >= 10 ? sp.toFixed(0) : sp.toFixed(1)} MB/s` : '')
})
const gpuNeedExtras = computed(() => !!gpuReport.value?.auto_install?.extras)
const gpuPendingRestart = computed(() =>
  (gpuInstall.value?.state === 'success' && !!gpuReport.value && !gpuReport.value.ready)
  || gpuPendingRemove.value)
const gpuPendingText = computed(() => gpuPendingRemove.value
  ? '已标记移除：重启服务后自动删掉数据目录里的 GPU 组件，回到 CPU 版 onnxruntime'
  : '✓ GPU 组件已安装到数据目录，重启服务后生效')
const gpuElapsed = computed(() => {
  const t = Number(gpuInstall.value?.started_at || 0)
  return t ? Math.max(0, Math.round(Date.now() / 1000 - t)) : 0
})
const gpuAutoInfo = computed(() => gpuReport.value?.gpu_libs || null)
// 只有 GPU 组件确实来自自动安装，才给「移除」入口（手动装的别误删）
const gpuAutoInstalled = computed(() => !!gpuAutoInfo.value?.present && !!gpuAutoInfo.value?.auto)
const showManualSteps = computed(() => !!gpuReport.value && !gpuPendingRestart.value)

function stopGpuPoll() { if (gpuPollTimer) { clearInterval(gpuPollTimer); gpuPollTimer = null } }
function syncGpuPoll() {
  if (gpuInstalling.value && !gpuPollTimer) gpuPollTimer = setInterval(loadGpuInstall, 1500)
  if (!gpuInstalling.value) stopGpuPoll()
}
async function loadGpuInstall() {
  const prev = gpuInstall.value?.state
  let st = null
  try { st = await get('/api/ocr/gpu/install', { silent: true }) } catch { /* 重启瞬时失败属正常 */ }
  if (st) {
    gpuInstall.value = st
    if (st.state !== 'running') gpuCancelling.value = false
    if (prev === 'running' && st.state === 'success') toast('GPU 组件已安装完成，重启服务后生效', 'success')
    if (prev === 'running' && st.state === 'cancelled') toast('已取消自动安装 GPU 组件', 'info')
    if (prev === 'running' && st.state === 'failed') toast('自动安装失败：' + (st.error || '未知原因'), 'error')
  }
  syncGpuPoll()
}
async function startGpuInstall() {
  try {
    gpuCancelling.value = false
    gpuInstall.value = await post('/api/ocr/gpu/install', {})
    toast('已开始自动安装 GPU 组件，下载需要几分钟，请稍候…', 'info')
    syncGpuPoll()
  } catch (e) {
    toast(e.message || '启动自动安装失败', 'error')
  }
}
// 取消安装：后端杀掉 pip 进程并清理半成品，状态很快变 cancelled（轮询会接着更新）
async function cancelGpuInstall() {
  if (gpuCancelling.value) return
  gpuCancelling.value = true
  try {
    const st = await post('/api/ocr/gpu/install/cancel', {})
    gpuInstall.value = st
    // 取消很快完成时响应已是 cancelled，此时轮询会停掉，这里自己收尾
    if (st?.state !== 'running') {
      gpuCancelling.value = false
      toast(st?.state === 'cancelled' ? '已取消自动安装 GPU 组件' : '正在取消安装…', 'info')
    } else {
      toast('正在取消安装…', 'info')
    }
  } catch (e) {
    gpuCancelling.value = false
    toast(e.message || '取消安装失败，请重启服务后再试', 'error')
  }
  syncGpuPoll()
}
// 重启后轮询健康检查，等后端回来再重新体检 GPU 环境
async function waitBackend(timeoutMs = 90000) {
  const t0 = Date.now()
  await new Promise(r => setTimeout(r, 1500))   // 先让旧进程退掉，避免旧进程还在时立刻判成功
  while (Date.now() - t0 < timeoutMs) {
    try {
      const r = await fetch('/api/health', { credentials: 'include', cache: 'no-store' })
      if (r.ok) return true
    } catch { /* 还没起来 */ }
    await new Promise(r => setTimeout(r, 1500))
  }
  return false
}
async function restartForGpu() {
  if (gpuRestarting.value) return
  gpuRestarting.value = true
  try {
    await post('/api/ocr/gpu/restart', {}, { silent: true })
  } catch (e) {
    gpuRestarting.value = false
    toast(e.message || '重启服务失败，请手动重启后端服务', 'error')
    return
  }
  const ok = await waitBackend()
  gpuRestarting.value = false
  if (!ok) { toast('服务重启后 90 秒内没连上，请检查后端进程或容器状态', 'error'); return }
  gpuPendingRemove.value = false
  gpuInstall.value = null
  await checkGpu(true)
  toast('服务已重启，已重新检查 GPU 环境', 'success')
}
async function removeAutoGpu() {
  if (gpuInstalling.value || gpuRestarting.value) return
  if (!window.confirm('移除自动安装到数据目录的 GPU 组件（onnxruntime-gpu 与 CUDA / cuDNN 运行库）？移除后本地 OCR 的 GPU 模式不可用，需要重新自动安装或手动安装。')) return
  try {
    const res = await post('/api/ocr/gpu/uninstall', {})
    if (res.pending_restart) {
      gpuPendingRemove.value = true
      toast(res.message || '已标记移除，重启服务后生效', 'success')
    } else {
      toast(res.message || '已移除', 'success')
      gpuPendingRemove.value = false
      await checkGpu(true)
    }
  } catch (e) { toast(e.message || '移除失败', 'error') }
}

async function checkGpu(force = false) {
  if (gpuChecking.value) return
  gpuChecking.value = true
  try {
    const url = force ? '/api/ocr/gpu/check?refresh=1' : '/api/ocr/gpu/check'
    gpuReport.value = await get(url, { silent: true })
    loadGpuInstall()
  } catch (e) {
    toast(e.message || '检查失败', 'error')
  } finally { gpuChecking.value = false }
}
// 切到 GPU 时自动检查：用户不用先跑脚本，只有检查不通过时才按面板提示去处理
watch([() => draft.value?.options?.device, () => draft.value?.engine, modal], ([dev, eng, open]) => {
  if (open && isOcr.value && eng === 'local' && dev === 'gpu' && !gpuReport.value && !gpuChecking.value) checkGpu(false)
})
async function copyCmd(cmd) {
  try {
    await navigator.clipboard.writeText(cmd)
    toast('已复制命令', 'success')
  } catch { toast('复制失败，请手动选中复制', 'error') }
}

function modelName(id) {
  const m = catalogMap.value[id]
  return m ? m.name : (id || '未选择')
}
function isModelInstalled(id) { return catalogMap.value[id]?.state === 'installed' }
function fmtSize(b) {
  const n = Number(b || 0)
  if (n >= 1024 * 1024 * 1024) return (n / 1024 / 1024 / 1024).toFixed(2) + ' GB'
  if (n >= 1024 * 1024) return (n / 1024 / 1024).toFixed(1) + ' MB'
  if (n >= 1024) return Math.round(n / 1024) + ' KB'
  return n + ' B'
}
function fmtSpeed(bps) { return fmtSize(bps) + '/s' }
function fmtEta(sec) {
  const n = Math.round(Number(sec || 0))
  if (n < 60) return n + ' 秒'
  if (n < 3600) return Math.floor(n / 60) + ' 分 ' + (n % 60) + ' 秒'
  return Math.floor(n / 3600) + ' 小时 ' + Math.floor((n % 3600) / 60) + ' 分'
}

async function startDownload(m) {
  if (!m) return
  try {
    await post(`/api/ocr/models/${m.id}/download`, null, { silent: true })
    await loadCatalog()
  } catch (e) { toast(e.message || '启动下载失败', 'error') }
}
async function cancelDownload(m) {
  if (!m) return
  try {
    await post(`/api/ocr/models/${m.id}/cancel`, null, { silent: true })
    await loadCatalog()
  } catch (e) { toast(e.message || '取消失败', 'error') }
}
async function removeModel(m) {
  if (!m) return
  const ok = await askConfirm(`确定卸载本地模型「${m.name}」？删除后下次使用需重新下载。`, '卸载本地模型', '确认卸载', true)
  if (!ok) return
  try {
    await del(`/api/ocr/models/${m.id}`)
    toast('已卸载本地模型', 'success')
    await loadCatalog()
  } catch (e) { /* 失败原因已由 api 层统一提示（含被引用提示） */ }
}

watch([() => props.kind, base], () => {
  if (isOcr.value) loadCatalog()
  else stopPolling()
}, { immediate: true })
</script>

<style scoped>
.pm-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; margin-bottom: 20px; }
.pm-head h3 { font-size: 17px; margin-bottom: 4px; }
.pm-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 18px; transition: opacity .16s ease; }
.pm-grid.refreshing { opacity: .78; }
.pm-card {
  position: relative; display: flex; flex-direction: column; overflow: hidden; color: #fff;
  border: 1px solid transparent; border-radius: 18px;
  box-shadow: var(--shadow); transition: transform .2s, box-shadow .2s;
  text-shadow: 0 1px 2px rgba(70,35,140,.28);
}
.pm-card:hover { transform: translateY(-4px); box-shadow: 0 10px 24px rgba(49,46,129,.3), 0 20px 48px rgba(49,46,129,.22); }
/* 向量化接口：淡紫渐变 */
.pm-card.is-emb { background: linear-gradient(140deg, #7c6ef0, #9b7bf5 55%, #b39bf8); }
/* 问答服务：偏蓝的淡紫，同为紫色系 */
.pm-card.is-qa { background: linear-gradient(140deg, #6d86f0, #8b93f5 55%, #a5a8f8); }
/* 重排序接口：青绿渐变，与向量化/问答一眼区分 */
.pm-card.is-rerank { background: linear-gradient(140deg, #1fa88f, #2bb9a0 55%, #57d2bb); }
/* 默认接口：金色描边 + 暖色光晕，和普通项一眼区分 */
.pm-card.default { border: 2px solid #f3b33d; box-shadow: 0 0 0 1px rgba(243,179,61,.4), 0 6px 20px rgba(243,179,61,.3), 0 16px 40px rgba(76,29,149,.2); }
.pm-headrow { display: flex; align-items: flex-start; gap: 12px; padding: 20px 20px 14px; }
.pm-icon {
  width: 46px; height: 46px; flex-shrink: 0; border-radius: 13px; display: flex; align-items: center; justify-content: center;
  font-size: 22px; background: rgba(255,255,255,.18); box-shadow: inset 0 0 0 1px rgba(255,255,255,.25);
}
.pm-ident { min-width: 0; flex: 1; padding-top: 2px; }
.pm-name { display: block; font-size: 16px; font-weight: 700; color: #fff; line-height: 1.35; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pm-sub { display: block; font-size: 12px; color: rgba(255,255,255,.7); margin-top: 2px; }
.pm-badges { display: flex; gap: 6px; margin-top: 6px; flex-wrap: wrap; }
.badge { font-size: 11px; font-weight: 600; padding: 2px 9px; border-radius: 20px; display: inline-flex; align-items: center; gap: 4px; }
.badge.default { background: linear-gradient(135deg, #f7c458, #ef9f1c); color: #fff; box-shadow: 0 2px 6px rgba(239,159,28,.4); text-shadow: none; }
.badge.off { background: rgba(255,255,255,.18); color: rgba(255,255,255,.85); }
.pm-tools { display: flex; gap: 6px; flex-shrink: 0; }
.icon-btn { width: 32px; height: 32px; padding: 0; border-radius: 9px; border-color: transparent; font-size: 13px; background: rgba(255,255,255,.14); color: #fff; }
.icon-btn.danger { color: #fff; }
.icon-btn:hover, .icon-btn.danger:hover { background: rgba(255,255,255,.28); color: #fff; border-color: transparent; }
.pm-url { margin: 0 20px 14px; display: flex; align-items: center; gap: 8px; background: rgba(255,255,255,.12); border-color: transparent; border-radius: 9px; padding: 8px 11px; font-size: 12px; color: rgba(255,255,255,.92); }
.pm-url .globe { flex-shrink: 0; opacity: .7; }
.pm-url .txt { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pm-stats { display: grid; grid-template-columns: 1.5fr 1fr 1fr; margin: 0 20px 16px; background: rgba(255,255,255,.12); border-color: transparent; border-radius: 11px; overflow: hidden; }
.pm-stat { padding: 9px 10px; min-width: 0; }
.pm-stat + .pm-stat { border-left: 1px solid rgba(255,255,255,.15); }
.pm-stat .k { display: block; font-size: 10px; color: rgba(255,255,255,.62); letter-spacing: .3px; margin-bottom: 2px; }
.pm-stat .v { display: block; font-size: 12.5px; font-weight: 600; color: #fff; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pm-stat .v.ok { color: #6ee7b7; }
.pm-stat .v.warn { color: rgba(255,255,255,.62); font-weight: 500; }
.pm-foot { margin-top: auto; display: flex; align-items: center; gap: 8px; padding: 12px 20px; border-top: 1px solid rgba(255,255,255,.15); }
.pm-foot .spacer { flex: 1; }
.act-btn { font-size: 12.5px; padding: 6px 12px; color: #fff; }
.act-btn:hover:not(:disabled) { background: rgba(255,255,255,.15); color: #fff; }
.test-line { margin: 0 20px 16px; padding: 9px 12px; border-radius: 9px; font-size: 12px; display: flex; gap: 8px; align-items: flex-start; }
.test-line.ok { background: rgba(255,255,255,.22); color: #fff; }
.test-line.bad { background: rgba(239,68,68,.3); color: #fecaca; }
.modal-mask { position: fixed; inset: 0; background: rgba(20,26,45,.42); display: flex; align-items: center; justify-content: center; z-index: 3000; padding: 16px; }
.modal { width: min(620px, 100%); max-height: 88vh; overflow-y: auto; background: #fff; border-radius: 14px; box-shadow: 0 18px 60px rgba(0,0,0,.2); }
.modal-head { display: flex; justify-content: space-between; align-items: center; padding: 16px 20px; border-bottom: 1px solid var(--line); }
.modal-head h3 { font-size: 16px; }
.modal-body { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; padding: 18px 20px; }
.modal-body .full { grid-column: 1 / -1; }
.modal-body label { display: block; margin-bottom: 6px; font-size: 13px; }
.modal-body input { width: 100%; }
.input-with-btn { display: flex; gap: 8px; }
.input-with-btn input { flex: 1; min-width: 0; }

/* 获取模型后的自定义浅色下拉：替代浏览器原生 datalist 黑底弹层 */
.model-picker { position: relative; }
.model-picker > input { padding-right: 38px; }
.model-picker.open > input { border-color: var(--primary); box-shadow: 0 0 0 3px rgba(79,70,229,.12); }
.model-caret {
  position: absolute; right: 4px; top: 50%; transform: translateY(-50%);
  width: 32px; height: 32px; padding: 0; border: 0; background: transparent;
  color: var(--muted); border-radius: 8px; font-size: 12px;
}
.model-caret:hover:not(:disabled) { background: var(--primary-soft); color: var(--primary); border: 0; transform: translateY(-50%); }
.model-caret .caret { display: inline-block; transition: transform .18s ease; }
.model-picker.open .caret { transform: rotate(180deg); }
.model-dropdown {
  position: absolute; left: 0; right: 0; top: calc(100% + 6px); z-index: 3100;
  background: #fff; border: 1px solid var(--line); border-radius: 12px;
  box-shadow: 0 12px 32px rgba(20,30,60,.16), 0 2px 8px rgba(20,30,60,.06);
  overflow: hidden; animation: pm-drop .14s ease;
}
@keyframes pm-drop { from { opacity: 0; transform: translateY(-4px); } to { opacity: 1; transform: translateY(0); } }
.model-drop-head {
  display: flex; justify-content: space-between; align-items: center; gap: 8px;
  padding: 7px 12px; font-size: 11.5px; color: var(--muted); white-space: nowrap;
  background: var(--line-soft); border-bottom: 1px solid var(--line);
}
.model-drop-head > span:first-child { overflow: hidden; text-overflow: ellipsis; }
.model-drop-tip { color: var(--primary); font-size: 11px; flex-shrink: 0; }
.model-drop-list { max-height: 210px; overflow-y: auto; padding: 5px; }
.model-option {
  width: 100%; display: flex; align-items: center; gap: 9px; text-align: left;
  padding: 8px 10px; border: 0; border-radius: 8px; background: transparent;
  font-size: 13px; color: var(--text);
}
.model-option:hover:not(:disabled), .model-option.active {
  background: var(--primary-soft); color: var(--primary); border: 0; transform: none;
}
.model-option.chosen { color: var(--primary); font-weight: 600; }
.model-dot { width: 6px; height: 6px; flex-shrink: 0; border-radius: 50%; background: var(--muted); }
.model-option.chosen .model-dot, .model-option.active .model-dot { background: var(--primary); }
.model-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; }
.model-check { color: var(--primary); font-size: 13px; font-weight: 700; }
.modal-actions { display: flex; justify-content: flex-end; gap: 10px; padding: 14px 20px; border-top: 1px solid var(--line); }
.ok-text { color: var(--ok); font-size: 12px; }
.warn-text-inline { color: var(--warn); font-size: 12px; }
.toggle { display: flex; align-items: center; gap: 8px; cursor: pointer; }
.toggle input { width: 16px; }
.hint-line { font-size: 12px; color: var(--muted); line-height: 1.55; }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
.tag { font-size: 11px; padding: 2px 8px; border-radius: 10px; }
.tag.green { background: #e9f9f0; color: var(--ok); }
.tag.red { background: var(--danger-soft); color: var(--danger); }
.empty-line { color: var(--muted); font-size: 13px; padding: 20px 0; }
/* OCR 接口：本地引擎石墨蓝灰，远程视觉灰藕紫，与紫 / 蓝紫 / 青绿区分 */
.pm-card.is-ocr { background: linear-gradient(140deg, #5b6b84, #73849e 55%, #8ea0b8); }
.pm-card.is-ocr.is-vision { background: linear-gradient(140deg, #9a7ab8, #ad8ec9 55%, #c2a8db); }
.engine-seg { display: inline-flex; gap: 4px; background: var(--line-soft); border-radius: 9px; padding: 3px; flex-wrap: wrap; width: 100%; }
.engine-seg button { flex: 1; border: none; background: transparent; padding: 7px 10px; font-size: 12.5px; color: var(--muted); border-radius: 7px; cursor: pointer; }
.engine-seg button:hover { color: var(--text); }
.engine-seg button:disabled { opacity: .45; cursor: not-allowed; }
.engine-seg button:disabled:hover { color: var(--muted); }
.engine-seg button.on { background: #fff; color: var(--primary); font-weight: 600; box-shadow: 0 1px 4px rgba(30, 40, 90, .12); }
.ocr-mbox { border: 1px solid var(--line); border-radius: 11px; padding: 12px 13px; background: var(--line-soft); display: flex; flex-direction: column; gap: 8px; }
.ocr-mdesc { font-size: 12.5px; color: var(--text); line-height: 1.6; }
.ocr-mmeta { font-size: 11.5px; color: var(--muted); line-height: 1.5; }
.ocr-line { display: flex; align-items: center; justify-content: space-between; gap: 10px; font-size: 12.5px; }
.ocr-line.ok { color: var(--ok); font-weight: 600; }
.ocr-dl { display: flex; flex-direction: column; gap: 7px; }
.ocr-dl-meta { display: flex; align-items: center; gap: 8px; font-size: 12px; color: var(--muted); flex-wrap: wrap; }
.ocr-dl-meta .spacer { flex: 1; }
.ocr-err { font-size: 12px; color: var(--danger); line-height: 1.5; word-break: break-all; }
.ocr-gpu { display: flex; align-items: center; gap: 9px; margin-top: 8px; flex-wrap: wrap; }
.ocr-gpu-panel { border: 1px solid var(--line); border-radius: 11px; padding: 11px 13px; background: var(--line-soft); display: flex; flex-direction: column; gap: 6px; }
.ocr-gpu-panel.ok { border-color: #bfe6d2; background: #f2fbf6; }
.ocr-gpu-sum { font-size: 12.5px; font-weight: 600; color: var(--warn); line-height: 1.6; }
.ocr-gpu-panel.ok .ocr-gpu-sum { color: var(--ok); }
.ocr-gpu-detail { font-size: 12px; color: var(--muted); line-height: 1.55; }
.ocr-gpu-step { display: flex; flex-direction: column; gap: 4px; margin-top: 2px; }
.ocr-gpu-tip { font-size: 12px; color: var(--text); line-height: 1.55; }
.ocr-gpu-cmd { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11.5px; color: var(--text); background: #fff; border: 1px solid var(--line); border-radius: 7px; padding: 7px 9px; word-break: break-all; cursor: pointer; }
.ocr-gpu-cmd:hover { border-color: var(--primary); color: var(--primary); }
/* GPU 组件自动安装 */
.gpu-auto { display: flex; flex-direction: column; gap: 7px; }
.gpu-auto-actions { display: flex; align-items: center; gap: 9px; flex-wrap: wrap; }
.gpu-auto-hint { font-size: 12px; color: var(--muted); line-height: 1.55; }
.gpu-auto-progress { display: flex; align-items: flex-start; gap: 10px; padding: 9px 11px; border: 1px solid var(--line); border-radius: 9px; background: #fff; }
.gpu-auto-body { display: flex; flex-direction: column; gap: 3px; min-width: 0; flex: 1; }
.gpu-auto-stage { font-size: 12.5px; font-weight: 600; color: var(--text); line-height: 1.5; }
.gpu-auto-step { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11.5px; color: var(--muted); line-height: 1.5; word-break: break-all; }
.gpu-auto-stat { font-size: 12px; font-weight: 600; color: var(--primary); line-height: 1.5; }
.gpu-cancel-btn { flex: 0 0 auto; align-self: flex-start; }
.gpu-spin { width: 15px; height: 15px; margin-top: 2px; flex: 0 0 auto; border: 2px solid var(--line); border-top-color: var(--primary); border-radius: 50%; animation: gpu-spin .8s linear infinite; }
@keyframes gpu-spin { to { transform: rotate(360deg); } }
.gpu-auto-done { display: flex; flex-direction: column; gap: 7px; padding: 9px 11px; border: 1px solid #bfe6d2; border-radius: 9px; background: #f2fbf6; }
.gpu-auto-ok { font-size: 12.5px; font-weight: 600; color: var(--ok); line-height: 1.5; }
.gpu-auto-fail { display: flex; flex-direction: column; gap: 5px; padding: 9px 11px; border: 1px solid #f0c4c4; border-radius: 9px; background: #fdf4f4; }
.gpu-auto-err { font-size: 12.5px; font-weight: 600; color: var(--danger); line-height: 1.5; word-break: break-word; }
.gpu-auto-tail { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px; color: var(--muted); line-height: 1.5; max-height: 128px; overflow-y: auto; background: #fff; border: 1px solid var(--line-soft); border-radius: 7px; padding: 6px 8px; white-space: pre-wrap; word-break: break-all; }
.gpu-manual-title { font-size: 12px; font-weight: 600; color: var(--muted); margin-top: 4px; }
.gpu-auto-remove { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; margin-top: 6px; }
.gpu-remove-btn { border: 1px solid var(--line); background: #fff; color: var(--muted); font-size: 11.5px; padding: 4px 10px; border-radius: 7px; cursor: pointer; }
.gpu-remove-btn:hover { border-color: var(--danger); color: var(--danger); }
@media (max-width: 640px) { .modal-body { grid-template-columns: 1fr; } }
</style>
