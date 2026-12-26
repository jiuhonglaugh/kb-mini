// ECharts 复用：按「图表键」管理一组实例（mount 时自动替换旧实例，统一 resize / dispose），
// 并集中注册本项目用到的图表模块，避免各页面重复 echarts.use([...])。
// 典型用法见 views/Dashboard.vue 下的 OverviewPanel / RecallPanel / OpsPanel。
import { onBeforeUnmount, onMounted } from 'vue'
import * as echarts from 'echarts/core'
import { LineChart, PieChart, BarChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent, GraphicComponent, MarkLineComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([
  LineChart, PieChart, BarChart,
  GridComponent, TooltipComponent, LegendComponent, GraphicComponent,
  MarkLineComponent, CanvasRenderer,
])

export { echarts }

/**
 * 一组 ECharts 实例的注册表。
 * - mount(key, el, option)：在该 DOM 上初始化并 setOption；同 key 已有实例会先 dispose
 * - dispose(key) / disposeAll()
 * - resize()：逐个 resize（隐藏容器 / 已销毁的实例会跳过错误）
 */
export function useEchartGroup() {
  const charts = new Map()

  function dispose(key) {
    const c = charts.get(key)
    if (c) {
      try { c.dispose() } catch { /* 已销毁 */ }
      charts.delete(key)
    }
  }

  function mount(key, el, option) {
    if (!el || !option) return null
    dispose(key)
    const chart = echarts.init(el)
    chart.setOption(option)
    charts.set(key, chart)
    return chart
  }

  function disposeAll() {
    for (const k of [...charts.keys()]) dispose(k)
  }

  function resize() {
    for (const c of charts.values()) {
      try { c.resize() } catch { /* 已销毁 */ }
    }
  }

  return { mount, dispose, disposeAll, resize, charts }
}

/**
 * 自动监听 window resize 并回调，组件卸载时移除监听并执行 onCleanup（通常用来 dispose 图表）。
 * 适合整页只有一组图表、不需要父级手动调 resize 的场景。
 */
export function useAutoResize(onResize, onCleanup) {
  onMounted(() => window.addEventListener('resize', onResize))
  onBeforeUnmount(() => {
    window.removeEventListener('resize', onResize)
    if (onCleanup) onCleanup()
  })
}
