// 全站统一的数值 / 时间格式化工具：避免同一指标在不同页面位数、空值写法不一致。
import dayjs from 'dayjs'
import relativeTime from 'dayjs/plugin/relativeTime'
import 'dayjs/locale/zh-cn'

dayjs.extend(relativeTime)
dayjs.locale('zh-cn')

/** 百分比：0.8234 -> '82%'；空值返回 '—' */
export function pct(v, digits = 0) {
  if (v === null || v === undefined || v === '') return '—'
  const n = Number(v)
  if (!Number.isFinite(n)) return '—'
  return (n * 100).toFixed(digits) + '%'
}

/** 分数（召回 / 重排分数）：默认 3 位小数，空值返回 '—' */
export function score(v, digits = 3) {
  if (v === null || v === undefined || v === '') return '—'
  const n = Number(v)
  return Number.isFinite(n) ? n.toFixed(digits) : '—'
}

/** 带正负号的小数（差异 / 增益）：默认 4 位小数 */
export function signed(v, digits = 4) {
  const n = Number(v || 0)
  if (!Number.isFinite(n)) return (0).toFixed(digits)
  return (n > 0 ? '+' : '') + n.toFixed(digits)
}

/** 带正负号并可带单位后缀的小数（用于 Δ 耗时 / Δ 百分比等），空值返回 '—' */
export function delta(v, digits = 2, suffix = '') {
  if (v === null || v === undefined || v === '') return '—'
  const n = Number(v)
  return Number.isFinite(n) ? (n > 0 ? '+' : '') + n.toFixed(digits) + suffix : '—'
}

/** 千分位整数：12345 -> '12,345' */
export function int(v) {
  return (v ?? 0).toLocaleString()
}

/** 字节数 -> 可读体积：1536 -> '1.5 KB' */
export function size(n) {
  if (!n) return '0 B'
  if (n < 1024) return n + ' B'
  if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB'
  return (n / 1024 / 1024).toFixed(1) + ' MB'
}

function toDay(v) {
  if (!v) return null
  let s = typeof v === 'string' ? v.replace(' ', 'T') : v
  // 数据库时间由 SQLite datetime('now') 写入，统一为无时区后缀的 UTC；
  // 这里补上 Z 后由 dayjs 转成浏览器本地时区，避免整体差 8 小时。
  // 已带 Z 或 ±HH:MM 的 ISO 字符串按原时区解析。
  if (typeof s === 'string' && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?(\.\d+)?$/.test(s)) {
    s += 'Z'
  }
  const d = dayjs(s)
  return d.isValid() ? d : null
}

/** 时间展示：UTC 的 ISO / SQLite 字符串都转成浏览器本地时间 'YYYY-MM-DD HH:mm:ss' */
export function time(s, fmt = 'YYYY-MM-DD HH:mm:ss') {
  if (!s) return '—'
  const d = toDay(s)
  return d ? d.format(fmt) : String(s).replace('T', ' ').slice(0, 19)
}

/** 相对时间（'3 分钟前'），用于列表 / 轨迹等轻量标题 */
export function fromNow(s) {
  if (!s) return '—'
  const d = toDay(s)
  return d ? d.fromNow() : String(s)
}

/** 浏览器本地时间字符串（'YYYY-MM-DD HH:mm:ss'）→ 数据库 UTC 字符串，用于时间范围筛选 */
export function toUtc(s) {
  if (!s) return ''
  const d = new Date(String(s).trim().replace(' ', 'T'))
  return Number.isNaN(d.getTime()) ? String(s) : d.toISOString().slice(0, 19).replace('T', ' ')
}

export { dayjs }
