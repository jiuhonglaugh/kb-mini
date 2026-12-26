<template>
  <!-- 全局确认弹窗（await askConfirm(...)） -->
  <transition name="cfm">
    <div v-if="confirmState.show" class="cfm-mask" @click.self="answerConfirm(false)">
      <div class="cfm-box" role="alertdialog">
        <div class="cfm-icon" :class="{ danger: confirmState.danger }">{{ confirmState.danger ? '⚠' : '❓' }}</div>
        <h3 class="cfm-title">{{ confirmState.title }}</h3>
        <p class="cfm-msg">{{ confirmState.message }}</p>
        <div class="cfm-actions">
          <button class="secondary cfm-btn" @click="answerConfirm(false)">取消</button>
          <button class="cfm-btn" :class="confirmState.danger ? 'danger-solid' : 'primary'" @click="answerConfirm(true)">{{ confirmState.okText }}</button>
        </div>
      </div>
    </div>
  </transition>

  <!-- 带勾选项的确认弹窗（如：重建/上传时是否去除空行） -->
  <transition name="cfm">
    <div v-if="optionConfirmState.show" class="cfm-mask" @click.self="answerOptionConfirm(false)">
      <div class="cfm-box" role="alertdialog">
        <div class="cfm-icon">❓</div>
        <h3 class="cfm-title">{{ optionConfirmState.title }}</h3>
        <p class="cfm-msg">{{ optionConfirmState.message }}</p>
        <label v-if="optionConfirmState.checkLabel" class="cfm-check">
          <input v-model="optionConfirmState.checked" type="checkbox" />
          <span>{{ optionConfirmState.checkLabel }}</span>
        </label>
        <div class="cfm-actions">
          <button class="secondary cfm-btn" @click="answerOptionConfirm(false)">取消</button>
          <button class="primary cfm-btn" @click="answerOptionConfirm(true)">{{ optionConfirmState.okText }}</button>
        </div>
      </div>
    </div>
  </transition>
</template>

<script setup>
import { confirmState, answerConfirm, optionConfirmState, answerOptionConfirm } from '../../api'
</script>

<style scoped>
.cfm-mask { position: fixed; inset: 0; background: rgba(18,20,34,.5); backdrop-filter: blur(3px); z-index: 10000; display: flex; align-items: center; justify-content: center; padding: 20px; }
.cfm-box { width: min(420px, 94vw); background: #fff; border-radius: 18px; padding: 30px 28px 24px; text-align: center; box-shadow: 0 24px 64px rgba(20,30,60,.28); }
.cfm-icon { width: 56px; height: 56px; border-radius: 50%; display: flex; align-items: center; justify-content: center; margin: 0 auto 16px; font-size: 27px; background: #eef2ff; color: var(--primary); }
.cfm-icon.danger { background: var(--danger-soft); color: var(--danger); }
.cfm-title { font-size: 18px; margin-bottom: 10px; }
.cfm-msg { color: var(--text-2); font-size: 14px; line-height: 1.7; margin-bottom: 18px; word-break: break-word; }
.cfm-check { display: flex; align-items: center; gap: 9px; width: fit-content; margin: 0 auto 22px; padding: 9px 13px; background: var(--line-soft); border-radius: 9px; font-size: 13px; color: var(--text); cursor: pointer; }
.cfm-check input { width: 16px; height: 16px; cursor: pointer; accent-color: var(--primary); margin: 0; }
.cfm-actions { display: flex; gap: 12px; justify-content: center; }
/* 弹窗按钮统一规格；实心危险 / 主色按钮样式在全局 style.css（.danger-solid / .primary），这里不再重复定义 */
.cfm-btn { min-width: 112px; height: 40px; padding: 0 18px; border-radius: 10px; font-weight: 600; }
.cfm-enter-active, .cfm-leave-active { transition: opacity .18s; }
.cfm-enter-active .cfm-box, .cfm-leave-active .cfm-box { transition: transform .18s; }
.cfm-enter-from, .cfm-leave-to { opacity: 0; }
.cfm-enter-from .cfm-box, .cfm-leave-to .cfm-box { transform: translateY(10px) scale(.97); }
</style>
