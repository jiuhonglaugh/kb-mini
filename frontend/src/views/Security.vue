<template>
  <div>
    <div class="page-head">
      <h1 class="head-title"><ShieldAlert :size="23" /> 安全 <span class="scope-pill global" title="接口响应 scope=global：全局配置，所有用户共用、仅管理员可改">作用域：全局 · 所有用户共用</span></h1>
      <p class="t2">自定义解析沙箱的包白名单 / 禁止操作 / 运行参数，以及 MCP 端点的访问白名单。均为全局配置，对所有用户生效；保存后即时生效。</p>
    </div>

    <SandboxConfigManager />
    <McpAccessManager />
  </div>
</template>

<script setup>
import { ShieldAlert } from 'lucide-vue-next'
import SandboxConfigManager from '../components/SandboxConfigManager.vue'
import McpAccessManager from '../components/McpAccessManager.vue'
</script>

<style scoped>
.page-head { margin-bottom: 22px; }
.page-head h1 { font-size: 23px; font-weight: 750; display: flex; align-items: center; gap: 9px; }
.head-title svg { color: var(--primary); }
.scope-pill { margin-left: 6px; font-size: 11px; font-weight: 600; padding: 2px 9px; border-radius: 20px; letter-spacing: .2px; white-space: nowrap; }
.scope-pill.global { color: var(--primary); background: var(--primary-soft); border: 1px solid var(--primary-2); }
</style>
