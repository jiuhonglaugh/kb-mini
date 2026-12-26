import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import { initPwa } from './pwa'
import { Toaster } from 'vue-sonner'
import 'vue-sonner/style.css'
import './style.css'

const app = createApp(App)
app.use(router)
// 全局挂载 Toaster（vue-sonner）：api.js 的 toast() 通过其函数式 API 发起通知
app.component('Toaster', Toaster)
app.mount('#app')

// 注册 Service Worker + 监听安装事件（PWA：可安装到桌面 / 主屏，见 部署与使用文档 7.13）
initPwa()
