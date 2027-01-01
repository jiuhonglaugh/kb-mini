// 统一的文件类型定义：切块方法支持类型、知识库按类型绑定方法、重建筛选共用。
// md 合并 markdown；json 合并 jsonl（同类后缀归一到同一标签）。
export const ALL_TYPES = ['txt', 'md', 'json', 'csv', 'log', 'docx', 'pdf', 'html', 'xml', 'yaml', 'image']

export const TYPE_HINT = {
  txt: '.txt', md: '.md/.markdown', json: '.json/.jsonl',
  csv: '.csv', log: '.log', docx: '.docx', pdf: '.pdf', html: '.html', xml: '.xml', yaml: '.yml',
  image: '.png/.jpg/.jpeg/.webp/.bmp',
}

const SUFFIX_TYPE = {
  txt: 'txt', text: 'txt', md: 'md', markdown: 'md', mdx: 'md',
  json: 'json', jsonl: 'json', csv: 'csv', log: 'log',
  docx: 'docx', doc: 'docx', pdf: 'pdf', html: 'html', htm: 'html', xml: 'xml', yaml: 'yaml', yml: 'yaml',
  png: 'image', jpg: 'image', jpeg: 'image', webp: 'image', bmp: 'image', tif: 'image', tiff: 'image',
}

// 按文件名推断归一化类型标签（与后端 services.file_type_of 一致）
export function fileTypeOf(filename) {
  const name = String(filename || '')
  const i = name.lastIndexOf('.')
  if (i < 0) return ''
  const ext = name.slice(i + 1).toLowerCase()
  return SUFFIX_TYPE[ext] || ext
}

// 方法是否声明支持该文件类型；types 为空视为支持全部（兼容旧方法）
export function methodSupports(method, ftype) {
  const types = method?.types || []
  if (!types.length) return true
  if (!ftype) return true
  return types.some(t => String(t).toLowerCase() === String(ftype).toLowerCase())
}

// ==================== 上传文件类型校验（与后端 services/common.validate_upload 一致）====================
// 上传允许的后缀（SUFFIX_TYPE 的键）；.doc 仅当文件实际是 docx 包才放行
export const UPLOAD_EXTS = Object.keys(SUFFIX_TYPE)
export const UPLOAD_ACCEPT = UPLOAD_EXTS.map(e => '.' + e).join(',')
export const UPLOAD_SUPPORT_TEXT = 'PDF / DOCX / Markdown / TXT / CSV / JSON / HTML / XML / YAML / LOG / 图片(PNG、JPG、JPEG、WEBP、BMP、TIF、TIFF)'

// 校验单个待上传文件：返回拒绝原因（中文，直接给用户看），空串表示可以上传
export async function uploadRejectReason(file) {
  const name = String(file?.name || '')
  const i = name.lastIndexOf('.')
  const ext = i >= 0 ? name.slice(i + 1).toLowerCase() : ''
  if (!ext) return `「${name}」缺少文件扩展名，无法判断类型；支持 ${UPLOAD_SUPPORT_TEXT}`
  if (!SUFFIX_TYPE[ext]) return `不支持的文件类型 .${ext}；支持 ${UPLOAD_SUPPORT_TEXT}`
  if (ext === 'doc') {
    // 旧版二进制 .doc 解析不了；文件头是 ZIP 包（PK\x03\x04）说明其实是 docx 改名，可放行
    let head = null
    try {
      const buf = await file.slice(0, 4).arrayBuffer()
      head = new Uint8Array(buf)
    } catch { /* 读不到文件头就按旧版 .doc 处理 */ }
    const isZip = !!head && head.length >= 4 && head[0] === 0x50 && head[1] === 0x4B && head[2] === 0x03 && head[3] === 0x04
    if (!isZip) return '不支持旧版 Word（.doc）格式，请用 Word / WPS 另存为 .docx 后再上传'
  }
  return ''
}

// 只列支持指定类型的方法（含未设置类型的兼容方法），过滤掉禁用项可选
export function methodsForType(methods, ftype, { includeDisabled = false } = {}) {
  return (methods || []).filter(m => (includeDisabled || m.enabled !== false) && methodSupports(m, ftype))
}
