// 备份与恢复页共用：接口前缀与纯函数（标签 / 远程目标校验 / 失败文案）
// 从 views/Backup.vue 抽出，供备份记录、备份配置、恢复面板及其弹窗共用。

export const BASE = '/api/admin/backup'

export const TYPE_LABELS = { local: '本地目录', s3: 'S3 兼容', ssh: 'SSH', webdav: 'WebDAV' }

export function typeLabel(t) {
  return TYPE_LABELS[t] || t
}

export function scheduleLabel(r) {
  const s = r.schedule || {}
  if (s.mode === 'daily') return `每天 ${s.time || '03:00'}`
  if (s.mode === 'interval') return `每 ${s.interval_minutes || 0} 分钟`
  return '仅手动'
}

export function contentLabel(r) {
  const s = r.sources || {}
  const parts = []
  if (s.database || (s.sqlite || s.postgres)) parts.push('数据库文件')
  if (s.uploads || s.files) parts.push('上传文件')
  return parts.length ? parts.join(' + ') : '未选择'
}

// 概览字段：按类型取对应值，没有则为空（模板用 v-if 隐藏）
export function overviewVal(r, key) {
  const t = r.type
  if (key === 'address') {
    // local 无"远程地址"概念，路径归到"远程目录"
    if (t === 'local') return ''
    if (t === 's3') return [r.endpoint, r.bucket].filter(Boolean).join(' / ')
    if (t === 'ssh') return r.host ? `${r.host}${r.port ? ':' + r.port : ''}` : ''
    if (t === 'webdav') return splitDavUrl(r.url).host
    return ''
  }
  if (key === 'dir') {
    if (t === 'local') return r.path || ''
    if (t === 's3') return r.prefix || ''
    if (t === 'ssh') return r.remote_dir || ''
    if (t === 'webdav') return splitDavUrl(r.url).path
    return ''
  }
  if (key === 'user') {
    if (t === 's3') return r.access_key || ''
    if (t === 'ssh' || t === 'webdav') return r.username || ''
    return ''
  }
  return ''
}

export function statusLabel(s) {
  return { ok: '成功', partial: '部分成功', failed: '失败', running: '备份中' }[s] || s
}

export function kindLabel(kinds) {
  if (!kinds || !kinds.length) return '—'
  const parts = []
  if (kinds.some(k => k === 'sqlite')) parts.push('SQLite 数据库')
  if (kinds.some(k => k === 'postgres')) parts.push('PostgreSQL')
  if (kinds.some(k => k.startsWith('files-'))) parts.push('文件')
  return parts.join(' + ') || kinds.join(', ')
}

export function scopeLabel(r) {
  const t = { local: '本地', s3: 'S3', ssh: 'SSH', webdav: 'WebDAV' }[r.target_type] || r.target_type
  return r.scope === 'local' ? '本地' : '远程·' + t
}

export function jobStatusText(st) {
  return { pending: '排队中', running: '进行中', done: '已完成', failed: '失败', cancelled: '已取消' }[st] || st
}

// 从备份结果中提取可读的失败原因（manifest.error / 失败目标明细）
export function backupFailDetail(data, fallback = '未知错误') {
  const err = (data?.error || '').trim().replace(/[;；\s]+$/, '')
  const failedTargets = (data?.targets || []).filter(t => t && t.status === 'failed')
  const targetErrs = failedTargets.map(t => `${t.name || t.type || '远程'}：${(t.error || '').trim() || '上传失败'}`)
  const parts = []
  if (err) parts.push(err)
  if (targetErrs.length) parts.push(targetErrs.join('；'))
  if (parts.length) return parts.join('；')
  return fallback
}

export function backupOkMsg(data, fallbackOk = '备份完成') {
  const id = data?.run_id
  return id ? `备份完成：${id}` : fallbackOk
}

// 远程目标必填字段（按类型），与后端 validate 保持一致；${ENV} 占位符算已填
export const REMOTE_REQUIRED = {
  local: [['path', '目录路径']],
  s3: [['endpoint', 'Endpoint'], ['bucket', 'Bucket'], ['access_key', 'Access Key'], ['secret_key', 'Secret Key']],
  ssh: [['host', '主机'], ['username', '用户'], ['remote_dir', '远程目录']],
  webdav: [['davHost', '主机地址'], ['davPath', '远程路径'], ['username', '用户名'], ['password', '密码']],
}

export function isFilled(v) {
  return v != null && String(v).trim() !== ''
}

// WebDAV：把完整 URL 拆成「主机地址 + 远程路径」两个输入框
export function splitDavUrl(url) {
  const s = (url || '').trim()
  if (!s) return { host: '', path: '' }
  const m = s.match(/^([a-zA-Z][a-zA-Z0-9+.\-]*:\/\/[^/]+)(\/.*)?$/)
  if (!m) return { host: s, path: '' }
  return { host: m[1], path: (m[2] || '').replace(/^\/+/, '') }
}

export function joinDavUrl(host, path) {
  const h = (host || '').trim().replace(/\/+$/, '')
  const p = (path || '').trim().replace(/^\/+/, '')
  return p ? h + '/' + p : h
}

export function validateRemoteForm(d) {
  const errs = {}
  if (!isFilled(d.name)) errs.name = '请填写名称'
  for (const [key, label] of (REMOTE_REQUIRED[d.type] || [])) {
    if (!isFilled(d[key])) errs[key] = `请填写${label}`
  }
  if (d.type === 'ssh' && !isFilled(d.password) && !isFilled(d.key_path)) {
    errs.password = '请填写密码或私钥路径（二选一）'
  }
  const s = d.sources || {}
  if (!s.database && !s.uploads) {
    errs.sources = '请至少选择一种备份内容'
  }
  return errs
}
