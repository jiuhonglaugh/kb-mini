<template>
  <div>
    <div class="page-head">
      <h1><DatabaseBackup :size="23" class="head-ic" /> 备份与恢复</h1>
      <p>配置自动/手动备份，将数据库文件与上传文件备份至本地目录、S3、SSH 或 WebDAV 远程。</p>
    </div>

    <div class="tabs">
      <button :class="{ active: tab === 'runs' }" @click="tab = 'runs'">备份记录</button>
      <button :class="{ active: tab === 'config' }" @click="tab = 'config'">备份配置</button>
      <button :class="{ active: tab === 'restore' }" @click="tab = 'restore'">恢复</button>
      <button :class="{ active: tab === 'cleanup' }" @click="tab = 'cleanup'">存储与清理</button>
    </div>

    <!-- 备份记录（含日志弹窗） -->
    <BackupRecords v-if="tab === 'runs'" @restore="onRestore" />

    <!-- 备份配置（含添加/编辑任务弹窗） -->
    <BackupConfig v-if="tab === 'config'" />

    <!-- 恢复 -->
    <RestorePanel v-if="tab === 'restore'" :initial-run="restoreRun" />

    <!-- 存储与清理：数据库记录与本地历史备份文件的保留天数、手动清理（原在「系统设置 → 数据清理」） -->
    <section v-if="tab === 'cleanup'" class="cleanup-tab">
      <div class="cleanup-head">
        <div>
          <h2>存储与清理</h2>
          <p class="sub">
            按保留天数清理过期数据：审计日志、问答历史、召回测试、日志文件，以及<b>本地历史备份文件</b>。
            文档本体与上传文件属于业务数据，不会被清理；远程备份的保留份数在各备份任务的「保留」策略里设置。
          </p>
        </div>
        <button class="ghost" @click="tab = 'config'">去备份配置设置任务保留策略 →</button>
      </div>
      <CleanupManager />
    </section>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'
import { DatabaseBackup } from 'lucide-vue-next'
import CleanupManager from '../components/CleanupManager.vue'
import BackupRecords from './backup/BackupRecords.vue'
import BackupConfig from './backup/BackupConfig.vue'
import RestorePanel from './backup/RestorePanel.vue'

const TAB_KEY = 'kb_backup_tab'
const tab = ref(['runs', 'config', 'restore'].includes(localStorage.getItem(TAB_KEY)) ? localStorage.getItem(TAB_KEY) : 'runs')
watch(tab, v => localStorage.setItem(TAB_KEY, v))

// 备份记录里点「恢复」时带过来的 run_id；RestorePanel 挂载后按它自动读取备份内容
const restoreRun = ref('')

function onRestore(runId) {
  restoreRun.value = runId
  tab.value = 'restore'
}
</script>

<style scoped>
.cleanup-tab { display: flex; flex-direction: column; gap: 16px; }
.cleanup-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; flex-wrap: wrap; }
.cleanup-head h2 { font-size: 18px; }
.cleanup-head .sub { margin: 4px 0 0; color: var(--muted); font-size: 12.5px; line-height: 1.6; max-width: 720px; }
.cleanup-head .sub b { color: var(--text); }

.page-head h1 { display: flex; align-items: center; gap: 9px; }
.head-ic { color: var(--primary); }

.tabs { display: flex; gap: 4px; border-bottom: 1px solid var(--line); margin-bottom: 18px; }
.tabs button { padding: 10px 16px; border: none; background: transparent; color: var(--text-2); font-size: 13.5px; font-weight: 600; cursor: pointer; border-bottom: 2px solid transparent; margin-bottom: -1px; }
.tabs button:hover { color: var(--text); }
.tabs button.active { color: var(--primary); border-bottom-color: var(--primary); }
</style>
