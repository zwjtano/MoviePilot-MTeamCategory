<!-- Derived from jxxghp/MoviePilot-Plugins BrushFlow 6.1.12 (GPL-3.0). Modified by zwjtano, 2026-12-30: isolated MTeamFlow workbench. -->
<script setup>
import { computed, ref, watch } from 'vue'
import { useDisplay } from 'vuetify'
import { cloneTask, normalizeTask } from '../utils'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  task: { type: Object, default: () => ({}) },
  sites: { type: Array, default: () => [] },
  downloaders: { type: Array, default: () => [] },
  globalDynamicDelete: { type: Boolean, default: false },
  saving: { type: Boolean, default: false },
})

const emit = defineEmits(['update:modelValue', 'save'])
const display = useDisplay()
const formRef = ref(null)
const activeTab = ref('base')
const localTask = ref(cloneTask())

const dialogTitle = computed(() => (localTask.value.id ? '编辑刷流任务' : '新建刷流任务'))
const siteName = computed(() => props.sites.find(item => item.value === Number(localTask.value.site_id))?.title || '未选择')
const scheduleText = computed(() => localTask.value.cron || `每 ${localTask.value.brush_interval || 10} 分钟`)

// 每次打开弹窗都从服务端任务快照重新创建本地草稿。
watch(
  () => props.modelValue,
  visible => {
    if (!visible) return
    localTask.value = cloneTask(props.task)
    activeTab.value = 'base'
  },
)

// 关闭编辑器并丢弃尚未保存的草稿。
function closeDialog() {
  emit('update:modelValue', false)
}

// 校验必填项后提交标准化任务数据。
async function saveTask() {
  const result = await formRef.value?.validate()
  if (result && !result.valid) return
  emit('save', normalizeTask(localTask.value))
}
</script>

<template>
  <VDialog
    :model-value="modelValue"
    scrollable
    :fullscreen="display.smAndDown.value"
    max-width="74rem"
    @update:model-value="value => emit('update:modelValue', value)"
  >
    <VCard class="mteamflow-editor">
      <VToolbar color="transparent" density="comfortable" class="mteamflow-editor__toolbar">
        <VToolbarTitle>{{ dialogTitle }}</VToolbarTitle>
        <VSpacer />
        <VBtn color="primary" variant="flat" prepend-icon="mdi-content-save" :loading="saving" @click="saveTask">
          保存任务
        </VBtn>
        <VBtn icon="mdi-close" variant="text" aria-label="关闭" @click="closeDialog" />
      </VToolbar>
      <VDivider />

      <VCardText class="mteamflow-editor__body">
        <VForm ref="formRef" class="mteamflow-editor__form" @submit.prevent="saveTask">
          <VTabs
            v-model="activeTab"
            :direction="display.mdAndUp.value ? 'vertical' : 'horizontal'"
            color="primary"
            class="mteamflow-editor__tabs"
          >
            <VTab value="base" prepend-icon="mdi-calendar-clock">基础与调度</VTab>
            <VTab value="selection" prepend-icon="mdi-filter-cog-outline">选种规则</VTab>
            <VTab value="limits" prepend-icon="mdi-gauge">运行限额</VTab>
            <VTab value="delete" prepend-icon="mdi-delete-clock-outline">删种规则</VTab>
            <VTab value="advanced" prepend-icon="mdi-tune-variant">高级</VTab>
          </VTabs>

          <VDivider :vertical="display.mdAndUp.value" />

          <VWindow v-model="activeTab" :touch="false" class="mteamflow-editor__window">
            <VWindowItem value="base">
              <section class="editor-section">
                <header class="editor-section__head">
                  <div>
                    <div class="text-subtitle-1 font-weight-medium">任务身份</div>
                    <div class="text-body-2 text-medium-emphasis">每个任务绑定一个站点和下载器</div>
                  </div>
                  <VChip size="small" color="primary" variant="tonal">必填</VChip>
                </header>
                <VRow>
                  <VCol cols="12" md="6">
                    <VTextField
                      v-model="localTask.name"
                      label="任务名称"
                      :rules="[value => !!String(value || '').trim() || '请输入任务名称']"
                    />
                  </VCol>
                  <VCol cols="12" md="6">
                    <VSelect
                      v-model="localTask.site_id"
                      :items="sites"
                      label="站点"
                      :rules="[value => !!value || '请选择站点']"
                    />
                  </VCol>
                  <VCol cols="12" md="6">
                    <VSelect
                      v-model="localTask.downloader"
                      :items="downloaders"
                      label="下载器"
                      :rules="[value => !!value || '请选择下载器']"
                    />
                  </VCol>
                  <VCol cols="12" md="6">
                    <VTextField v-model="localTask.save_path" label="保存目录" placeholder="启用时必填，请使用独立空目录" :rules="[v => !localTask.enabled || !!v?.trim() || '启用前请指定独立目录']" />
                  </VCol>
                </VRow>
                <VAlert type="info" variant="tonal" density="compact" class="mb-3">
                  仅管理你有权分发的资源。锁定 429 分区。清单留空时自动按选种规则筛选，填写后仅处理清单内的资源。新任务默认暂停。
                </VAlert>
                <VTextarea
                  v-model="localTask.authorization"
                  label="限定清单（可选）· 每行一项"
                  hint="站点资源 ID 和 40 位 BTIH 用冒号分隔。请按获授权的原始种子核对，禁止填写口令、密钥或链接。"
                  persistent-hint rows="3" auto-grow
                  :rules="[v => (v || '').split(/\r?\n/).every(x => !x.trim() || /^\s*[1-9][0-9]{0,11}\s*[:：]\s*[0-9a-fA-F]{40}\s*$/.test(x)) || '请检查资源 ID 和 BTIH 格式']"
                />
                <div class="editor-switches">
                  <VSwitch v-model="localTask.enabled" label="启用任务" color="primary" hide-details inset />
                  <VSwitch v-model="localTask.notify" label="发送通知" color="primary" hide-details inset />
                </div>
              </section>

              <section class="editor-section">
                <header class="editor-section__head">
                  <div>
                    <div class="text-subtitle-1 font-weight-medium">刷新计划</div>
                    <div class="text-body-2 text-medium-emphasis">刷流刷新和下载状态检查分别调度</div>
                  </div>
                </header>
                <VRow>
                  <VCol cols="12" md="6">
                    <VTextField
                      v-model.number="localTask.brush_interval"
                      type="number"
                      min="1"
                      max="1440"
                      label="刷流刷新周期（分钟）"
                    />
                  </VCol>
                  <VCol cols="12" md="6">
                    <VTextField
                      v-model.number="localTask.check_interval"
                      type="number"
                      min="1"
                      max="1440"
                      label="状态检查周期（分钟）"
                    />
                  </VCol>
                  <VCol cols="12" md="6">
                    <VTextField v-model="localTask.cron" label="CRON 表达式" placeholder="留空使用固定刷新周期" />
                  </VCol>
                  <VCol cols="12" md="6">
                    <VTextField
                      v-model="localTask.active_time_range"
                      label="开启时间段"
                      placeholder="如 00:00-08:00"
                    />
                  </VCol>
                </VRow>
              </section>

              <section class="editor-section">
                <header class="editor-section__head">
                  <div>
                    <div class="text-subtitle-1 font-weight-medium">站点分享率控制</div>
                    <div class="text-body-2 text-medium-emphasis">根据最新站点统计自动等待或恢复刷流</div>
                  </div>
                </header>
                <VSwitch
                  v-model="localTask.site_ratio_control"
                  label="启用站点分享率控制"
                  color="primary"
                  hide-details
                  inset
                />
                <VRow v-if="localTask.site_ratio_control">
                  <VCol cols="12" md="6">
                    <VTextField
                      v-model.number="localTask.site_ratio_target"
                      type="number"
                      min="0.01"
                      step="0.01"
                      label="目标分享率"
                      :rules="[value => Number(value) > 0 || '请输入大于 0 的目标分享率']"
                    />
                  </VCol>
                </VRow>
              </section>
            </VWindowItem>

            <VWindowItem value="selection">
              <section class="editor-section">
                <header class="editor-section__head">
                  <div>
                    <div class="text-subtitle-1 font-weight-medium">来源与促销</div>
                    <div class="text-body-2 text-medium-emphasis">沿用站点列表页或 RSS 获取链路</div>
                  </div>
                </header>
                <VRow>
                  <VCol cols="12" md="6">
                    <VSelect
                      v-model="localTask.freeleech"
                      label="促销"
                      :items="[
                        { title: '全部（包括普通）', value: '' },
                        { title: '免费', value: 'free' },
                        { title: '2X 免费', value: '2xfree' },
                      ]"
                    />
                  </VCol>
                  <VCol cols="12" md="6">
                    <VSelect
                      v-model="localTask.hr"
                      label="排除 H&R"
                      :items="[
                        { title: '是', value: 'yes' },
                        { title: '否', value: 'no' },
                      ]"
                    />
                  </VCol>
                </VRow>
                <div class="editor-switches">
                  <VSwitch v-model="localTask.rss_support" label="仅保留 RSS 与 429 的交集" color="primary" hide-details inset />
                  <VSwitch v-model="localTask.except_subscribe" label="排除订阅" color="primary" hide-details inset />
                  <VSwitch v-model="localTask.site_hr_active" label="全站 H&R" color="primary" hide-details inset />
                  <VSwitch v-model="localTask.strict_admission" label="严格准入（仅 qB，禁用自动删除）" color="primary" hide-details inset />
                </div>
                <template v-if="localTask.hr === 'yes' && !localTask.strict_admission && !localTask.site_hr_active">
                  <VSwitch v-model="localTask.allow_unmarked" label="允许未标注考核的种子参与筛选" color="primary" hide-details inset />
                  <VAlert :type="localTask.allow_unmarked ? 'warning' : 'info'" variant="tonal" density="compact">
                    未标注不代表免考核。开启后，未标注的种子仍须通过免费、体积等规则，添加后不会自动清理。明确有考核、字段异常的条目仍会跳过。
                  </VAlert>
                </template>
                <template v-if="localTask.strict_admission">
                  <VAlert type="info" variant="tonal" density="compact">
                    仅允许免费种子，必须排除订阅。全站考核需关闭排除 H&amp;R，已有一项即暂停新增。其他任务需排除 H&amp;R 且有明确的免考核标签。
                  </VAlert>
                  <VTextField v-model.number="localTask.min_free_minutes" type="number" min="1" label="最少剩余免费分钟（必填）" />
                </template>
                <VTextField v-if="!localTask.site_hr_active" v-model="localTask.non_hr_label" label="站点明确免考核的标签（精确匹配）" hint="仅填写站点明确表示免考核的标签。考核标记优先。" persistent-hint />
              </section>

              <section class="editor-section">
                <header class="editor-section__head">
                  <div>
                    <div class="text-subtitle-1 font-weight-medium">候选过滤</div>
                    <div class="text-body-2 text-medium-emphasis">范围字段支持单值或“最小值-最大值”</div>
                  </div>
                </header>
                <VRow>
                  <VCol cols="12" md="4">
                    <VTextField v-model="localTask.size" label="种子大小（GB）" placeholder="10-80" />
                  </VCol>
                  <VCol cols="12" md="4">
                    <VTextField v-model="localTask.seeder" label="做种人数" placeholder="1-10" />
                  </VCol>
                  <VCol cols="12" md="4">
                    <VTextField v-model="localTask.pubtime" label="发布时间（分钟）" placeholder="5-120" />
                  </VCol>
                  <VCol cols="12" md="4">
                    <VTextField v-model.number="localTask.timezone_offset" type="number" label="站点时区偏移（小时）" />
                  </VCol>
                  <VCol cols="12" md="8">
                    <VTextField v-model="localTask.include" label="包含规则" placeholder="支持正则表达式" />
                  </VCol>
                  <VCol cols="12">
                    <VTextField v-model="localTask.exclude" label="排除规则" placeholder="支持正则表达式" />
                  </VCol>
                </VRow>
              </section>
            </VWindowItem>

            <VWindowItem value="limits">
              <section class="editor-section">
                <header class="editor-section__head">
                  <div>
                    <div class="text-subtitle-1 font-weight-medium">新增任务上限</div>
                    <div class="text-body-2 text-medium-emphasis">达到任一上限后停止为当前任务新增种子</div>
                  </div>
                </header>
                <VRow>
                  <VCol cols="12" md="6">
                    <VTextField v-model.number="localTask.disksize" type="number" min="0" label="保种体积（GB）" />
                  </VCol>
                  <VCol cols="12" md="6">
                    <VTextField v-model.number="localTask.maxdlcount" type="number" min="0" label="同时下载任务数" />
                  </VCol>
                  <VCol cols="12" md="6">
                    <VTextField v-model.number="localTask.maxupspeed" type="number" min="0" label="总上传带宽（KB/s）" />
                  </VCol>
                  <VCol cols="12" md="6">
                    <VTextField v-model.number="localTask.maxdlspeed" type="number" min="0" label="总下载带宽（KB/s）" />
                  </VCol>
                </VRow>
              </section>
              <section class="editor-section">
                <header class="editor-section__head">
                  <div>
                    <div class="text-subtitle-1 font-weight-medium">单种限速</div>
                    <div class="text-body-2 text-medium-emphasis">只作用于当前任务新添加的种子</div>
                  </div>
                </header>
                <VRow>
                  <VCol cols="12" md="6">
                    <VTextField v-model.number="localTask.up_speed" type="number" min="0" label="上传限速（KB/s）" />
                  </VCol>
                  <VCol cols="12" md="6">
                    <VTextField v-model.number="localTask.dl_speed" type="number" min="0" label="下载限速（KB/s）" />
                  </VCol>
                </VRow>
              </section>
            </VWindowItem>

            <VWindowItem value="delete">
              <VAlert type="warning" variant="tonal" density="compact" class="mb-3">
                开启后符合条件的任务与文件会一起删除。共享目录请保持关闭。严格准入时禁止自动清理。
                <VSwitch v-model="localTask.allow_cleanup" :disabled="localTask.strict_admission" label="允许自动删种并删除对应文件" color="error" hide-details inset />
              </VAlert>
              <section class="editor-section">
                <header class="editor-section__head">
                  <div>
                    <div class="text-subtitle-1 font-weight-medium">
                      {{ globalDynamicDelete ? '全局删种托管' : '删除模式' }}
                    </div>
                    <div class="text-body-2 text-medium-emphasis">
                      {{ globalDynamicDelete ? '选择此任务是否参加全局阈值兜底淘汰' : '动态模式会在超过体积阈值后按现有算法托管删种' }}
                    </div>
                  </div>
                </header>
                <VBtnToggle v-model="localTask.proxy_delete" mandatory color="primary" divided>
                  <VBtn :value="false">{{ globalDynamicDelete ? '不参与托管' : '按条件删除' }}</VBtn>
                  <VBtn :value="true">{{ globalDynamicDelete ? '参与全局托管' : '动态删种' }}</VBtn>
                </VBtnToggle>
                <VRow v-if="localTask.proxy_delete && !globalDynamicDelete">
                  <VCol cols="12">
                    <VTextField
                      v-model="localTask.delete_size_range"
                      label="动态删种阈值（GB）"
                      placeholder="如 350-500"
                    />
                  </VCol>
                </VRow>
              </section>
              <section class="editor-section">
                <header class="editor-section__head">
                  <div>
                    <div class="text-subtitle-1 font-weight-medium">触发条件</div>
                    <div class="text-body-2 text-medium-emphasis">普通模式满足任一条件即删除</div>
                  </div>
                </header>
                <VRow>
                  <VCol cols="12" md="4">
                    <VTextField v-model.number="localTask.seed_time" type="number" min="0" label="做种时间（小时）" />
                  </VCol>
                  <VCol cols="12" md="4">
                    <VTextField v-model.number="localTask.hr_seed_time" type="number" min="0" label="H&R 做种时间（小时）" />
                  </VCol>
                  <VCol cols="12" md="4">
                    <VTextField v-model.number="localTask.seed_ratio" type="number" min="0" label="分享率" />
                  </VCol>
                  <VCol cols="12" md="4">
                    <VTextField v-model.number="localTask.seed_size" type="number" min="0" label="上传量（GB）" />
                  </VCol>
                  <VCol cols="12" md="4">
                    <VTextField v-model.number="localTask.download_time" type="number" min="0" label="下载超时（小时）" />
                  </VCol>
                  <VCol cols="12" md="4">
                    <VTextField v-model.number="localTask.seed_inactivetime" type="number" min="0" label="未活动时间（分钟）" />
                  </VCol>
                  <VCol cols="12" md="4">
                    <VTextField v-model.number="localTask.seed_avgspeed" type="number" min="0" label="平均上传速度（KB/s）" />
                  </VCol>
                  <VCol cols="12" md="8">
                    <VTextField v-model="localTask.delete_except_tags" label="删除排除标签" />
                  </VCol>
                </VRow>
                <VSwitch
                  v-model="localTask.del_no_free"
                  label="删除促销过期的未完成下载"
                  color="primary"
                  hide-details
                  inset
                />
              </section>
            </VWindowItem>

            <VWindowItem value="advanced">
              <section class="editor-section">
                <header class="editor-section__head">
                  <div>
                    <div class="text-subtitle-1 font-weight-medium">下载器适配</div>
                    <div class="text-body-2 text-medium-emphasis">保留原有分类、提示跳过和自动归档能力</div>
                  </div>
                </header>
                <VRow>
                  <VCol cols="12" md="6">
                    <VTextField v-model="localTask.qb_category" label="qBittorrent 分类" />
                  </VCol>
                  <VCol cols="12" md="6">
                    <VTextField v-model.number="localTask.auto_archive_days" type="number" min="0" label="自动归档天数" />
                  </VCol>
                  <VCol cols="12">
                    <VTextField
                      v-model="localTask.tag"
                      label="下载器标签后缀（可选）"
                      placeholder="留空使用独立任务编号"
                      hint="自动添加 MTF429 和任务编号。带其他标签的种子不会自动删除。"
                      persistent-hint
                    />
                  </VCol>
                </VRow>
              </section>
            </VWindowItem>
          </VWindow>

          <VSheet tag="aside" class="mteamflow-editor__summary">
            <div class="text-subtitle-1 font-weight-medium">配置摘要</div>
            <dl>
              <div><dt>站点</dt><dd>{{ siteName }}</dd></div>
              <div><dt>下载器</dt><dd>{{ localTask.downloader || '未选择' }}</dd></div>
              <div><dt>刷新</dt><dd>{{ scheduleText }}</dd></div>
              <div><dt>检查</dt><dd>每 {{ localTask.check_interval || 5 }} 分钟</dd></div>
              <div><dt>时段</dt><dd>{{ localTask.active_time_range || '全天' }}</dd></div>
              <div><dt>目标分享率</dt><dd>{{ localTask.site_ratio_control ? localTask.site_ratio_target || '未设置' : '关闭' }}</dd></div>
              <div><dt>促销</dt><dd>{{ localTask.freeleech === '2xfree' ? '2X 免费' : localTask.freeleech === 'free' ? '免费' : '全部' }}</dd></div>
              <div><dt>保种上限</dt><dd>{{ localTask.disksize ? `${localTask.disksize} GB` : '不限' }}</dd></div>
              <div><dt>删除</dt><dd>{{ localTask.proxy_delete ? '动态删种' : '按条件删除' }}</dd></div>
            </dl>
          </VSheet>
        </VForm>
      </VCardText>
    </VCard>
  </VDialog>
</template>

<style scoped>
.mteamflow-editor {
  max-block-size: min(90dvh, 58rem);
}

.mteamflow-editor__toolbar {
  flex: 0 0 auto;
  padding-inline: 8px;
  z-index: 4;
  backdrop-filter: blur(var(--transparent-blur, 0px));
  background-color: rgba(var(--v-theme-surface), var(--transparent-opacity-heavy, 1));
}

.mteamflow-editor__body {
  padding: 0;
}

.mteamflow-editor__form {
  display: grid;
  grid-template-columns: 12rem auto minmax(0, 1fr) minmax(12rem, 0.34fr);
  min-block-size: 34rem;
}

.mteamflow-editor__tabs {
  padding: 12px 8px;
}

.mteamflow-editor__window {
  min-inline-size: 0;
  padding: 20px;
}

.editor-section {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.editor-section + .editor-section {
  margin-block-start: 28px;
  padding-block-start: 24px;
  border-block-start: 1px solid rgba(var(--v-border-color), var(--v-border-opacity));
}

.editor-section__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.editor-switches {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 24px;
}

.mteamflow-editor__summary {
  padding: 20px 16px;
  border-inline-start: 1px solid rgba(var(--v-border-color), var(--v-border-opacity));
}

.mteamflow-editor__summary dl {
  display: grid;
  gap: 12px;
  margin: 18px 0 0;
}

.mteamflow-editor__summary dl > div {
  display: flex;
  justify-content: space-between;
  gap: 12px;
}

.mteamflow-editor__summary dt {
  color: rgba(var(--v-theme-on-surface), var(--v-medium-emphasis-opacity));
}

.mteamflow-editor__summary dd {
  margin: 0;
  text-align: end;
  overflow-wrap: anywhere;
}

@media (max-width: 959px) {
  .mteamflow-editor {
    max-block-size: none;
  }

  .mteamflow-editor__form {
    grid-template-columns: 1fr;
    min-block-size: 0;
  }

  .mteamflow-editor__tabs {
    max-inline-size: 100%;
    padding-block: 0;
    overflow-x: auto;
  }

  .mteamflow-editor__window {
    padding: 16px;
  }

  .mteamflow-editor__summary {
    border-inline-start: 0;
    border-block-start: 1px solid rgba(var(--v-border-color), var(--v-border-opacity));
  }
}

@media (max-width: 599px) {
  .mteamflow-editor__toolbar :deep(.v-toolbar-title) {
    font-size: 1rem;
  }

  .mteamflow-editor__toolbar :deep(.v-btn__content) {
    white-space: normal;
  }

}
</style>
