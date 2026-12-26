<template>
  <div class="teams-page">
    <div class="page-head">
      <h1><UsersIcon :size="22" class="head-ic" /> 团队与权限</h1>
      <p class="t2">按团队分别管理：团队设置与邀请码、成员与角色、团队知识库、文档权限。</p>
    </div>
    <TeamPanel />
  </div>
</template>

<script setup>
import { Users as UsersIcon } from 'lucide-vue-next'
import TeamPanel from '../components/TeamPanel.vue'
</script>

<style scoped>
.teams-page { max-width: 1480px; }
.page-head { margin-bottom: 14px; }
.page-head h1 { font-size: 20px; }
.head-ic { color: var(--primary); }
</style>
