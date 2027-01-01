<template>
  <transition name="modal">
    <div v-if="modelValue" class="pwd-mask" @click.self="close">
      <div class="pwd-box">
        <div class="pwd-head">
          <h3>🔒 修改密码</h3>
          <button class="secondary small" @click="close">关闭</button>
        </div>
        <div class="field">
          <label>当前密码</label>
          <input v-model="oldPwd" type="password" autocomplete="current-password" placeholder="输入当前密码" @keyup.enter="doChangePwd" />
        </div>
        <div class="field">
          <label>新密码（至少 6 位）</label>
          <input v-model="newPwd" type="password" autocomplete="new-password" placeholder="输入新密码" />
        </div>
        <div class="field">
          <label>确认新密码</label>
          <input v-model="confirmPwd" type="password" autocomplete="new-password" placeholder="再次输入新密码" @keyup.enter="doChangePwd" />
        </div>
        <div v-if="confirmPwd && newPwd !== confirmPwd" class="pwd-mismatch">两次输入的新密码不一致</div>
        <div v-else-if="sameAsOld" class="pwd-mismatch">新密码不能与当前密码相同</div>
        <div class="divider"></div>
        <div class="row" style="justify-content:flex-end">
          <button @click="close">取消</button>
          <button class="primary" @click="doChangePwd" :disabled="!canSavePwd || pwdSaving">{{ pwdSaving ? '保存中…' : '确认修改' }}</button>
        </div>
      </div>
    </div>
  </transition>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { put, toast } from '../../api'

const props = defineProps({ modelValue: { type: Boolean, default: false } })
const emit = defineEmits(['update:modelValue'])

const oldPwd = ref('')
const newPwd = ref('')
const confirmPwd = ref('')
const pwdSaving = ref(false)
// 浏览器自动填充可能把「当前密码」同时填进新密码框，导致“改了但没变”，这里明确拦住
const sameAsOld = computed(() => newPwd.value.length > 0 && newPwd.value === oldPwd.value)
const canSavePwd = computed(() =>
  oldPwd.value.length > 0 && newPwd.value.length >= 6 && newPwd.value === confirmPwd.value && !sameAsOld.value
)

// 每次打开都清空上一次的输入
watch(() => props.modelValue, (open) => {
  if (open) { oldPwd.value = ''; newPwd.value = ''; confirmPwd.value = '' }
})

function close() {
  emit('update:modelValue', false)
}

async function doChangePwd() {
  if (!canSavePwd.value) {
    if (newPwd.value !== confirmPwd.value) toast('两次输入的新密码不一致', 'error')
    else if (sameAsOld.value) toast('新密码不能与当前密码相同', 'error')
    return
  }
  pwdSaving.value = true
  try {
    await put('/api/auth/password', { old_password: oldPwd.value, new_password: newPwd.value })
    close()
    toast('密码已修改', 'success')
  } catch (e) {
    /* 失败原因已由 api 层统一提示（含标题） */
  } finally {
    pwdSaving.value = false
  }
}
</script>

<style scoped>
.pwd-mask { position: fixed; inset: 0; background: rgba(18,20,34,.5); backdrop-filter: blur(3px); z-index: 10001; display: flex; align-items: center; justify-content: center; padding: 20px; }
.pwd-box { width: min(400px, 94vw); background: #fff; border-radius: 16px; padding: 24px; box-shadow: 0 24px 64px rgba(20,30,60,.28); }
.pwd-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 18px; }
.pwd-head h3 { font-size: 17px; }
.pwd-box .field { margin-bottom: 14px; }
.pwd-box .field label { display: block; margin-bottom: 6px; font-size: 13px; color: var(--text-2); }
.pwd-box .field input { width: 100%; }
.pwd-mismatch { color: var(--danger); font-size: 12px; margin-bottom: 4px; }
.pwd-box .divider { margin: 6px 0 16px; }
</style>
