<template>
  <!-- 添加/编辑远程目标弹窗 -->
  <div class="modal-mask" @click.self="$emit('close')">
    <div class="modal remote-modal">
      <div class="modal-head">
        <h3>{{ form.editIndex >= 0 ? '编辑远程目标' : '添加远程目标' }}</h3>
        <button class="mini" @click="$emit('close')"><X :size="14" /> 关闭</button>
      </div>
      <div class="remote-form-body">
        <div class="type-picker">
          <button v-for="t in remoteTypes" :key="t.value" :class="['type-opt', { active: form.data.type === t.value }]"
            @click="$emit('pick-type', t.value)">
            <component :is="t.icon" :size="17" />
            <span>{{ t.label }}</span>
          </button>
        </div>

        <div class="grid2">
          <div class="field full"><label>名称 <span class="req">*</span></label><input v-model="form.data.name" placeholder="给目标起个名字" :class="{ invalid: errors.name }" /><span v-if="errors.name" class="err-tip">{{ errors.name }}</span></div>
        </div>

        <!-- local -->
        <div class="grid2" v-if="form.data.type === 'local'">
          <div class="field full"><label>目录路径 <span class="req">*</span></label><input v-model="form.data.path" placeholder="D:/backup 或 /data/backups" :class="{ invalid: errors.path }" /><span v-if="errors.path" class="err-tip">{{ errors.path }}</span></div>
        </div>
        <!-- s3 -->
        <div class="grid2" v-if="form.data.type === 's3'">
          <div class="field"><label>Endpoint <span class="req">*</span></label><input v-model="form.data.endpoint" placeholder="http://host:9000" :class="{ invalid: errors.endpoint }" /><span v-if="errors.endpoint" class="err-tip">{{ errors.endpoint }}</span></div>
          <div class="field"><label>Bucket <span class="req">*</span></label><input v-model="form.data.bucket" :class="{ invalid: errors.bucket }" /><span v-if="errors.bucket" class="err-tip">{{ errors.bucket }}</span></div>
          <div class="field"><label>Region</label><input v-model="form.data.region" /></div>
          <div class="field"><label>前缀</label><input v-model="form.data.prefix" placeholder="kb-mini/" /></div>
          <div class="field"><label>Access Key <span class="req">*</span></label><input v-model="form.data.access_key" :class="{ invalid: errors.access_key }" /><span v-if="errors.access_key" class="err-tip">{{ errors.access_key }}</span></div>
          <div class="field"><label>Secret Key <span class="req">*</span></label><input v-model="form.data.secret_key" type="password" :class="{ invalid: errors.secret_key }" /><span v-if="errors.secret_key" class="err-tip">{{ errors.secret_key }}</span></div>
          <div class="field checkbox-field full"><label><input v-model="form.data.path_style" type="checkbox" /> path-style（MinIO/自建）</label></div>
        </div>
        <!-- ssh -->
        <div class="grid2" v-if="form.data.type === 'ssh'">
          <div class="field"><label>主机 <span class="req">*</span></label><input v-model="form.data.host" :class="{ invalid: errors.host }" /><span v-if="errors.host" class="err-tip">{{ errors.host }}</span></div>
          <div class="field"><label>端口</label><input v-model.number="form.data.port" type="number" /></div>
          <div class="field"><label>用户 <span class="req">*</span></label><input v-model="form.data.username" :class="{ invalid: errors.username }" /><span v-if="errors.username" class="err-tip">{{ errors.username }}</span></div>
          <div class="field"><label>密码 <span class="req">*</span>（或私钥）</label><input v-model="form.data.password" type="password" :class="{ invalid: errors.password }" /><span v-if="errors.password" class="err-tip">{{ errors.password }}</span></div>
          <div class="field"><label>私钥路径</label><input v-model="form.data.key_path" :class="{ invalid: errors.password }" /></div>
          <div class="field"><label>远程目录 <span class="req">*</span></label><input v-model="form.data.remote_dir" :class="{ invalid: errors.remote_dir }" /><span v-if="errors.remote_dir" class="err-tip">{{ errors.remote_dir }}</span></div>
        </div>
        <!-- webdav -->
        <div class="grid2" v-if="form.data.type === 'webdav'">
          <div class="field"><label>主机地址 <span class="req">*</span></label><input v-model="form.data.davHost" placeholder="http://192.168.1.251:5005" :class="{ invalid: errors.davHost }" /><span v-if="errors.davHost" class="err-tip">{{ errors.davHost }}</span></div>
          <div class="field"><label>远程路径 <span class="req">*</span></label><input v-model="form.data.davPath" placeholder="back_up/kb-mini" :class="{ invalid: errors.davPath }" /><span v-if="errors.davPath" class="err-tip">{{ errors.davPath }}</span></div>
          <div class="field"><label>用户名 <span class="req">*</span></label><input v-model="form.data.username" :class="{ invalid: errors.username }" /><span v-if="errors.username" class="err-tip">{{ errors.username }}</span></div>
          <div class="field"><label>密码 <span class="req">*</span></label><input v-model="form.data.password" type="password" :class="{ invalid: errors.password }" /><span v-if="errors.password" class="err-tip">{{ errors.password }}</span></div>
        </div>

        <h4 class="sec-title">备份内容</h4>
        <div class="source-toggles">
          <label><input v-model="form.data.sources.database" type="checkbox" /> 数据库文件<span class="hint">自动备份当前启用的数据库</span></label>
          <label><input v-model="form.data.sources.uploads" type="checkbox" /> 上传文件<span class="hint">uploads 目录</span></label>
          <span v-if="errors.sources" class="err-tip">{{ errors.sources }}</span>
        </div>

        <h4 class="sec-title">定时备份</h4>
        <div class="grid3">
          <div class="field">
            <label>模式</label>
            <select v-model="form.data.schedule.mode">
              <option value="once">仅手动</option>
              <option value="daily">每天</option>
              <option value="interval">间隔</option>
            </select>
          </div>
          <div class="field" v-if="form.data.schedule.mode === 'daily'">
            <label>执行时间</label>
            <input v-model="form.data.schedule.time" placeholder="03:00" />
          </div>
          <div class="field" v-if="form.data.schedule.mode === 'interval'">
            <label>间隔(分钟)</label>
            <input v-model.number="form.data.schedule.interval_minutes" type="number" min="1" />
          </div>
          <div class="field checkbox-field" v-if="form.data.schedule.mode !== 'once'">
            <label><input v-model="form.data.schedule.run_on_start" type="checkbox" /> 守护启动时立即备份一次</label>
          </div>
        </div>

        <div class="grid2 retention-row">
          <div class="field"><label>保留数量</label><input v-model.number="form.data.retention.max_count" type="number" min="1" /></div>
          <div class="field"><label>保留天数(0=不限)</label><input v-model.number="form.data.retention.max_days" type="number" min="0" /></div>
        </div>
        <div class="field checkbox-field enable-row"><label><input type="checkbox" v-model="form.data.enabled" /> 启用此备份任务<span class="hint">禁用时「立即备份」和定时备份都不会执行</span></label></div>
        <div class="test-result form-test" v-if="testResult">{{ testResult }}</div>
      </div>
      <div class="modal-foot">
        <button class="ghost" @click="$emit('test')" :disabled="testing"><Activity :size="14" /> {{ testing ? '测试中…' : '测试连接' }}</button>
        <button class="secondary" @click="$emit('close')">取消</button>
        <button class="mini primary" @click="$emit('save')" :disabled="saving">
          <Save :size="14" /> {{ saving ? '保存中…' : '保存目标' }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { HardDrive, Cloud, Terminal, Globe, X, Activity, Save } from 'lucide-vue-next'

defineProps({
  form: { type: Object, required: true },
  errors: { type: Object, default: () => ({}) },
  saving: { type: Boolean, default: false },
  testing: { type: Boolean, default: false },
  testResult: { type: String, default: '' },
})
defineEmits(['close', 'pick-type', 'save', 'test'])

const remoteTypes = [
  { value: 'local', label: '本地目录', icon: HardDrive },
  { value: 's3', label: 'S3 兼容', icon: Cloud },
  { value: 'ssh', label: 'SSH', icon: Terminal },
  { value: 'webdav', label: 'WebDAV', icon: Globe },
]
</script>

<style scoped>
/* 表单基础 */
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.grid3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
.field { margin-bottom: 8px; }
.field label { display: block; font-size: 11.5px; color: var(--text-2); margin-bottom: 4px; font-weight: 600; }
.field input, .field select { width: 100%; padding: 5px 8px; font-size: 12px; height: 32px; }
.field .hint { display: block; font-size: 10.5px; color: var(--muted); margin-top: 3px; }
.field.full { grid-column: 1 / -1; }
.checkbox-field label { display: flex; align-items: center; gap: 7px; font-weight: 500; }
input[type="checkbox"] { width: 15px; height: 15px; accent-color: var(--primary); }
.sec-title { font-size: 13px; margin: 12px 0 8px; padding-top: 10px; border-top: 1px solid var(--line); }
h4.sec-title { font-size: 12.5px; font-weight: 700; }
.source-toggles { display: flex; flex-direction: column; gap: 9px; }
.source-toggles label { display: flex; align-items: center; gap: 8px; font-size: 12.5px; font-weight: 600; color: var(--text-2); }
.source-toggles label .hint { display: inline; margin: 0; font-weight: 400; }
.retention-row { margin-top: 4px; padding-top: 12px; border-top: 1px solid var(--line); }
.test-result { margin-top: 8px; font-size: 11.5px; color: #fff; background: rgba(255,255,255,.16); padding: 6px 9px; border-radius: 6px; word-break: break-all; }
.test-result.form-test { margin-top: 12px; }
.req { color: #d14343; font-weight: 700; }
.err-tip { display: block; color: #d14343; font-size: 10.5px; margin-top: 3px; }
.field input.invalid, .field select.invalid { border-color: #d14343 !important; background: #fff6f6; }

.mini { display: inline-flex; align-items: center; gap: 4px; padding: 5px 9px; font-size: 11px; border: 1px solid var(--line); background: var(--bg); border-radius: 6px; cursor: pointer; color: var(--text-2); }
.mini:hover { background: var(--line-soft); }
.mini.primary { background: var(--primary); color: #fff; border-color: transparent; }
.mini.primary:hover { opacity: .9; }
button:disabled { opacity: .5; cursor: not-allowed; }

/* 弹窗外壳 */
.modal-mask { position: fixed; inset: 0; background: rgba(0,0,0,.4); display: flex; align-items: center; justify-content: center; z-index: 100; padding: 20px; }
.modal { background: var(--card-bg, #fff); border-radius: 13px; width: min(720px, 100%); max-height: 80vh; display: flex; flex-direction: column; overflow: hidden; }
.modal-head { display: flex; justify-content: space-between; align-items: center; padding: 16px 20px; border-bottom: 1px solid var(--line); }
.modal-head h3 { font-size: 15px; }
.modal-foot { display: flex; justify-content: flex-end; gap: 8px; align-items: center; padding: 13px 20px; border-top: 1px solid var(--line); }
.modal-foot .mini.primary { padding: 7px 16px; }

/* 远程目标弹窗 */
.remote-modal { width: min(600px, 100%); }
.remote-form-body { padding: 16px 20px; overflow: auto; }
.type-picker { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-bottom: 16px; }
.type-opt { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px; padding: 12px 4px; border: 1px solid var(--line); border-radius: 9px; background: var(--bg); color: var(--text-2); font-size: 11.5px; cursor: pointer; transition: .15s; }
.type-opt:hover { border-color: var(--primary); }
.type-opt.active { border-color: var(--primary); background: var(--primary); color: #fff; }

@media (max-width: 720px) {
  .grid2, .grid3 { grid-template-columns: 1fr; }
}
</style>
