// 统一的文件类型定义：切块方法支持类型、知识库按类型绑定方法、重建筛选共用。
// md 合并 markdown；json 合并 jsonl（同类后缀归一到同一标签）。
export const ALL_TYPES = ['txt', 'md', 'json', 'csv', 'log', 'docx', 'pdf', 'html', 'xml', 'yaml']

export const TYPE_HINT = {
  txt: '.txt', md: '.md/.markdown', json: '.json/.jsonl',
  csv: '.csv', log: '.log', docx: '.docx', pdf: '.pdf', html: '.html', xml: '.xml', yaml: '.yml',
}

const SUFFIX_TYPE = {
  txt: 'txt', text: 'txt', md: 'md', markdown: 'md', mdx: 'md',
  json: 'json', jsonl: 'json', csv: 'csv', log: 'log',
  docx: 'docx', doc: 'docx', pdf: 'pdf', html: 'html', htm: 'html', xml: 'xml', yaml: 'yaml', yml: 'yaml',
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

// 只列支持指定类型的方法（含未设置类型的兼容方法），过滤掉禁用项可选
export function methodsForType(methods, ftype, { includeDisabled = false } = {}) {
  return (methods || []).filter(m => (includeDisabled || m.enabled !== false) && methodSupports(m, ftype))
}
