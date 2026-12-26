<template>
  <!-- PWA 安装引导（桌面 / 主屏幕）：支持一键安装时走浏览器弹窗，否则给出图文步骤 -->
  <transition name="pwa">
    <div v-if="open" class="pwa-mask" @click.self="open = false">
      <div class="pwa-box" role="dialog" aria-modal="true" aria-label="安装 KB Mini 到桌面">
        <div class="pwa-head">
          <img class="pwa-logo" src="/icons/icon-192.png" alt="KB Mini" />
          <div class="pwa-title">
            <h3>安装 KB Mini 到桌面</h3>
            <p>装好后像独立 App 一样打开：独立窗口、无地址栏，可固定到任务栏 / 手机主屏幕。</p>
          </div>
          <button class="ghost pwa-close" aria-label="关闭" @click="open = false"><X :size="18" /></button>
        </div>

        <!-- 浏览器支持一键安装 -->
        <template v-if="pwa.canPrompt">
          <div class="pwa-tip ok">当前浏览器支持一键安装。点击「立即安装」，在随后弹出的确认框里选择「安装」即可。</div>
          <div class="pwa-actions">
            <button class="ghost" @click="open = false">稍后再说</button>
            <button class="primary" :disabled="installing" @click="doInstall">
              <Download :size="16" /> {{ installing ? '正在唤起安装…' : '立即安装' }}
            </button>
          </div>
        </template>

        <!-- iOS / iPadOS：没有 beforeinstallprompt，只能手动添加 -->
        <template v-else-if="pwa.ios">
          <ol class="pwa-steps">
            <li>用 <b>Safari</b> 打开本页面（其他浏览器可能没有该入口）；</li>
            <li>点底部工具栏中间的 <b>分享</b> 按钮（方框带向上箭头）；</li>
            <li>在弹出列表中选择 <b>添加到主屏幕</b>，名称保持「KB Mini」，点右上角 <b>添加</b>；</li>
            <li>回到主屏幕，点「KB Mini」图标即以全屏应用方式打开。</li>
          </ol>
        </template>

        <!-- 其他浏览器：给出各端手动入口 -->
        <template v-else>
          <ol class="pwa-steps">
            <li><b>Chrome / Edge（桌面）</b>：地址栏右侧的 <b>安装</b> 图标，或右上角菜单 → <b>投放、保存和分享 → 安装页面为应用</b>（Edge：<b>应用 → 将此站点作为应用安装</b>）；</li>
            <li><b>Android Chrome / Edge</b>：右上角 <b>⋮</b> → <b>安装应用</b> / <b>添加到主屏幕</b>；</li>
            <li><b>Safari（iOS / iPadOS）</b>：底部 <b>分享</b> → <b>添加到主屏幕</b>。</li>
          </ol>
        </template>

        <div v-if="!pwa.secure" class="pwa-tip warn">
          <b>当前是明文 HTTP 访问</b>（非 HTTPS、也非 localhost），浏览器会禁用安装能力与离线外壳 —— 页面本身不受影响。要启用安装，请让运维给 8010 端口套上 HTTPS 反向代理（如 Nginx + 证书）；或在服务器本机用 <code>http://localhost:8010</code> 打开后再安装。
        </div>
        <div v-else-if="!pwa.supported" class="pwa-tip warn">当前浏览器不支持 PWA 安装，建议换用 Chrome / Edge（桌面、Android）或 Safari（iOS）。</div>
        <div v-else-if="!pwa.canPrompt && !pwa.ios" class="pwa-tip">当前浏览器暂未提供一键安装入口，按上面步骤从浏览器菜单手动安装即可；若菜单里没有这些项，请确认是通过 HTTPS 或 localhost 访问。</div>
      </div>
    </div>
  </transition>
</template>

<script setup>
import { ref } from 'vue'
import { X, Download } from 'lucide-vue-next'
import { toast } from '../../api'
import { pwa, promptInstall } from '../../pwa'

const open = ref(false)
const installing = ref(false)

// 入口：浏览器能直接装就唤起安装弹窗，否则打开步骤说明
function start() {
  if (pwa.canPrompt) doInstall()
  else open.value = true
}

async function doInstall() {
  installing.value = true
  const outcome = await promptInstall()
  installing.value = false
  if (outcome === 'accepted') {
    open.value = false
    toast('已安装，可从桌面 / 开始菜单启动 KB Mini', 'success')
  } else if (outcome === 'dismissed') {
    open.value = false
    toast('已取消安装，可随时从左侧「安装到桌面」再次安装', 'info')
  } else {
    // 拿不到浏览器安装事件（如明文 HTTP、浏览器不支持）：展示手动步骤
    open.value = true
  }
}

defineExpose({ start })
</script>

<style scoped>
.pwa-mask { position: fixed; inset: 0; background: rgba(18,20,34,.5); backdrop-filter: blur(3px); z-index: 10001; display: flex; align-items: center; justify-content: center; padding: 20px; }
.pwa-box { width: min(520px, 94vw); max-height: 88vh; overflow: auto; background: #fff; border-radius: 18px; padding: 24px; box-shadow: 0 24px 64px rgba(20,30,60,.28); }
.pwa-head { display: flex; align-items: flex-start; gap: 14px; margin-bottom: 16px; }
.pwa-logo { width: 52px; height: 52px; border-radius: 13px; flex-shrink: 0; box-shadow: 0 4px 14px rgba(99,102,241,.3); }
.pwa-title { flex: 1; min-width: 0; }
.pwa-title h3 { font-size: 17px; font-weight: 700; color: var(--text); margin-bottom: 4px; }
.pwa-title p { font-size: 12.5px; color: var(--text-2); line-height: 1.6; }
.pwa-close { position: static; padding: 6px; color: var(--muted); flex-shrink: 0; }
.pwa-steps { margin: 0 0 14px; padding-left: 20px; font-size: 13.5px; color: var(--text-2); line-height: 1.9; }
.pwa-steps li { margin-bottom: 6px; }
.pwa-steps b { color: var(--text); }
.pwa-tip { font-size: 12.5px; line-height: 1.7; color: var(--text-2); background: var(--bg); border: 1px solid var(--line); border-radius: 10px; padding: 10px 12px; margin-bottom: 14px; }
.pwa-tip.ok { background: var(--ok-soft); border-color: #bfe8d0; color: #0f7a3d; }
.pwa-tip.warn { background: var(--warn-soft); border-color: #f5dfb5; color: #8a5300; }
.pwa-tip code { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; background: rgba(0,0,0,.06); padding: 1px 5px; border-radius: 4px; }
.pwa-actions { display: flex; justify-content: flex-end; gap: 10px; }
.pwa-enter-active, .pwa-leave-active { transition: opacity .18s; }
.pwa-enter-active .pwa-box, .pwa-leave-active .pwa-box { transition: transform .18s; }
.pwa-enter-from, .pwa-leave-to { opacity: 0; }
.pwa-enter-from .pwa-box, .pwa-leave-to .pwa-box { transform: translateY(10px) scale(.97); }
</style>
