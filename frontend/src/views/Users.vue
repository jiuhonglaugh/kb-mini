<template>
  <div class="users-page">
    <div class="page-head">
      <h1><UserCogIcon :size="22" class="head-ic" /> 用户管理</h1>
      <p class="t2">系统管理员可管理全部用户并配置权限；获授「用户管理」权限的用户只能管理自己创建的子用户，不能给他人配置权限。团队内角色与文档权限请到「团队与权限」中配置。</p>
    </div>
    <UserCapsPanel />
  </div>
</template>

<script setup>
import { UserCog as UserCogIcon } from 'lucide-vue-next'
import UserCapsPanel from '../components/UserCapsPanel.vue'
</script>

<style scoped>
.users-page { width: 100%; }
.page-head { margin-bottom: 14px; }
.page-head h1 { font-size: 20px; }
.head-ic { color: var(--primary); }
</style>
