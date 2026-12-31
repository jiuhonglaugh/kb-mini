// ECharts HTML tooltip 的内容会被塞进 DOM（innerHTML）。全站 CSP 是 style-src 'self'，
// 内联 style 属性会被浏览器拦截（控制台报 "Applying inline style violates ... style-src 'self'"），
// 所以 tooltip 的 HTML 一律用 style.css 里的 .kb-tt-* class，动态颜色（圆点）用 SVG 的 fill 属性。
// 改动这些 class 时同步改 style.css 末尾的「ECharts HTML tooltip」一节。

export function ttDot(color) {
  return `<svg class="kb-tt-dot" width="8" height="8" viewBox="0 0 8 8" aria-hidden="true">` +
    `<circle cx="4" cy="4" r="4" fill="${color}"></circle></svg>`
}

export function ttTitle(text) {
  return `<div class="kb-tt-title">${text}</div>`
}

// 一行：彩色圆点 + 系列名 + 右侧加粗数值
export function ttRow(color, name, value) {
  return `<div class="kb-tt-row">${ttDot(color)}<span class="kb-tt-name">${name}</span>` +
    `<b class="kb-tt-val">${value}</b></div>`
}

export function ttSub(html) {
  return `<div class="kb-tt-sub">${html}</div>`
}

export function ttEmpty(text) {
  return `<div class="kb-tt-empty">${text}</div>`
}
