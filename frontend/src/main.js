import { CanvasRenderer } from 'echarts/renderers'
import { BarChart, GraphChart, LineChart } from 'echarts/charts'
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import ElementPlus, { provideGlobalConfig } from 'element-plus'
import elementEn from 'element-plus/es/locale/lang/en'
import elementJa from 'element-plus/es/locale/lang/ja'
import elementZhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'
import 'element-plus/theme-chalk/dark/css-vars.css'
import { computed, createApp } from 'vue'
import VChart from 'vue-echarts'

import App from './App.vue'
import { i18n } from './i18n'
import router from './router'
import './style.css'
import './theme'

echarts.use([LineChart, BarChart, GraphChart, GridComponent, TooltipComponent, LegendComponent, CanvasRenderer])

const app = createApp(App)
app.component('VChart', VChart)
app.use(router)
app.use(ElementPlus)
// Provided at the app level (not via <el-config-provider>) so programmatic
// ElMessageBox dialogs, which render outside the component tree, follow the
// UI language too.
const elementLocales = { en: elementEn, ja: elementJa, 'zh-CN': elementZhCn }
provideGlobalConfig(
  computed(() => ({ locale: elementLocales[i18n.global.locale.value] ?? elementEn })),
  app,
  true,
)
app.use(i18n)
app.mount('#app')
