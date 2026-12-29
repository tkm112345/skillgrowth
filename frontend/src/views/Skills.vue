<script setup>
import { ElMessage } from 'element-plus'
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import { api } from '../api'
import { confirmAction } from '../confirm'
import { useBusy } from '../busy'
import { tagStyle } from '../hue'

const { t, tm, locale } = useI18n()
const { busy: saving, run } = useBusy()
const route = useRoute()
const skills = ref([])
const loading = ref(true)
const highlightId = ref(route.query.highlight || null)
const dialog = ref(false)
const form = reactive({ name: '', category: '', proficiency: 0 })
const editingSkillId = ref(null)
const csvDialog = ref(false)
const csvFile = ref(null)
const importingCsv = ref(false)
const exportingCsv = ref(false)
const projects = ref([])
const selectedProjectIds = ref([])
// Only write project links back once they've actually been loaded, so a
// failed load can't silently wipe the skill's existing links on save.
const projectLinksLoaded = ref(false)

const proficiencyTexts = computed(() => tm('skills.proficiencyLevels'))

async function reload() {
  skills.value = await api.getSkills()
}

async function scrollToHighlighted() {
  await nextTick()
  document.querySelector('.row-highlight')?.scrollIntoView({ block: 'center' })
  setTimeout(() => (highlightId.value = null), 2000)
}

onMounted(async () => {
  try {
    await reload()
    if (highlightId.value) await scrollToHighlighted()
  } catch (e) {
    ElMessage.error(t('common.loadError'))
  } finally {
    loading.value = false
  }
})

watch(
  () => route.query.highlight,
  (value) => {
    if (value) {
      highlightId.value = value
      scrollToHighlighted()
    }
  }
)

function rowClassName({ row }) {
  return row.id === highlightId.value ? 'row-highlight' : ''
}

function formatDate(iso) {
  return new Date(iso).toLocaleDateString(locale.value)
}

// experience_years is derived server-side from linked, dated projects/
// employments; null when the skill has none, so the cell stays blank.
function formatExperience(years) {
  if (years == null) return ''
  const whole = Math.floor(years)
  return whole < 1 ? t('skills.experienceUnderOneYear') : t('skills.experienceYears', whole)
}

const STALE_DAYS = 180

function isStale(row) {
  const lastSeen = new Date(row.last_observed_at)
  const daysSince = (Date.now() - lastSeen.getTime()) / (1000 * 60 * 60 * 24)
  return daysSince > STALE_DAYS
}

function openAddDialog() {
  editingSkillId.value = null
  Object.assign(form, { name: '', category: '', proficiency: 0 })
  dialog.value = true
}

function formatProjectLabel(project) {
  const start = project.start_date || '?'
  const end = project.end_date || t('skills.projectPresent')
  return `${project.title} (${start} – ${end})`
}

async function openEditDialog(row) {
  editingSkillId.value = row.id
  Object.assign(form, { name: row.name, category: row.category, proficiency: row.proficiency || 0 })
  selectedProjectIds.value = []
  projectLinksLoaded.value = false
  dialog.value = true
  try {
    const [projectList, linked] = await Promise.all([api.getProjects(), api.getSkillProjects(row.id)])
    // A project restored from a backup without its evidence can't carry a link.
    projects.value = projectList.filter((p) => p.evidence_id)
    selectedProjectIds.value = linked.project_ids
    projectLinksLoaded.value = true
  } catch (e) {
    ElMessage.error(t('common.loadError'))
  }
}

function clearProficiency() {
  form.proficiency = 0
}

async function submit() {
  if (!form.name.trim()) {
    ElMessage.warning(t('common.fillRequired'))
    return
  }
  const proficiency = form.proficiency || null
  try {
    if (editingSkillId.value) {
      await api.updateSkill(editingSkillId.value, form.name, form.category, proficiency)
      if (projectLinksLoaded.value) {
        await api.setSkillProjects(editingSkillId.value, selectedProjectIds.value)
      }
      ElMessage.success(t('skills.updated'))
    } else {
      await api.addSkill(form.name, form.category, proficiency)
      ElMessage.success(t('skills.added'))
    }
    dialog.value = false
    await reload()
  } catch (e) {
    ElMessage.error(t('common.saveError'))
  }
}

async function remove(id) {
  if (!(await confirmAction(t('skills.confirmDelete')))) return
  try {
    await api.deleteSkill(id)
    await reload()
  } catch (e) {
    ElMessage.error(t('common.deleteError'))
  }
}

async function toggleResumeInclusion(row) {
  const next = !row.include_in_resume
  row.include_in_resume = next
  try {
    await api.setSkillResumeInclusion(row.id, next)
  } catch (e) {
    row.include_in_resume = !next
    ElMessage.error(t('skills.resumeToggleError'))
  }
}

function handleCsvFileChange(uploadFile) {
  csvFile.value = uploadFile.raw
}

async function submitCsvImport() {
  if (!csvFile.value) return
  importingCsv.value = true
  try {
    const result = await api.importSkillsCsv(csvFile.value)
    ElMessage.success(t('skills.csvImportSuccess', { count: result.imported.length }))
    csvFile.value = null
    csvDialog.value = false
    await reload()
  } finally {
    importingCsv.value = false
  }
}

async function exportCsv() {
  exportingCsv.value = true
  try {
    const blob = await api.exportSkillsCsv()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'skills.csv'
    a.click()
    URL.revokeObjectURL(url)
  } catch (e) {
    ElMessage.error(t('skills.csvExportError', { error: e.message }))
  } finally {
    exportingCsv.value = false
  }
}
</script>

<template>
  <div class="header-row">
    <div>
      <h1 class="page-title">{{ t('skills.title') }}</h1>
      <p class="page-subtitle">{{ t('skills.subtitle') }}</p>
    </div>
    <div class="header-actions">
      <el-button @click="csvDialog = true">{{ t('skills.importCsv') }}</el-button>
      <el-button :loading="exportingCsv" @click="exportCsv">{{ t('skills.exportCsv') }}</el-button>
      <el-button type="primary" @click="openAddDialog">{{ t('skills.add') }}</el-button>
    </div>
  </div>

  <el-table :data="skills" v-loading="loading" row-key="id" :row-class-name="rowClassName" style="width: 100%">
    <el-table-column :label="t('skills.columnSkill')" min-width="200">
      <template #default="{ row }">
        {{ row.name }}
        <el-tag v-if="row.is_sample" size="small" type="info" plain class="sample-tag">
          {{ t('common.sampleBadge') }}
        </el-tag>
      </template>
    </el-table-column>
    <el-table-column :label="t('skills.columnCategory')" width="140">
      <template #default="{ row }"><el-tag :style="tagStyle(row.category)" plain>{{ row.category }}</el-tag></template>
    </el-table-column>
    <el-table-column :label="t('skills.columnProficiency')" width="140">
      <template #default="{ row }">
        <!-- The level labels are sentences, too long for a table cell: shown on hover instead. -->
        <el-tooltip :content="proficiencyTexts[row.proficiency - 1]" :disabled="!row.proficiency" placement="top">
          <el-rate :model-value="row.proficiency || 0" disabled size="small" />
        </el-tooltip>
      </template>
    </el-table-column>
    <el-table-column :label="t('skills.columnExperience')" width="120" class-name="nowrap-col" label-class-name="nowrap-col">
      <template #default="{ row }">{{ formatExperience(row.experience_years) }}</template>
    </el-table-column>
    <el-table-column :label="t('skills.columnEvidence')" width="90">
      <template #default="{ row }">{{ row.evidence_count }}</template>
    </el-table-column>
    <el-table-column :label="t('skills.columnFirstSeen')" width="120">
      <template #default="{ row }">{{ formatDate(row.first_observed_at) }}</template>
    </el-table-column>
    <el-table-column :label="t('skills.columnLastSeen')" width="150">
      <template #default="{ row }">
        {{ formatDate(row.last_observed_at) }}
        <el-tag v-if="isStale(row)" type="warning" size="small">{{ t('skills.stale') }}</el-tag>
      </template>
    </el-table-column>
    <el-table-column :label="t('skills.columnIncludeInResume')" width="110" align="center">
      <template #default="{ row }">
        <el-switch :model-value="row.include_in_resume" @change="toggleResumeInclusion(row)" />
      </template>
    </el-table-column>
    <el-table-column width="140">
      <template #default="{ row }">
        <el-button size="small" text @click="openEditDialog(row)">{{ t('common.edit') }}</el-button>
        <el-button size="small" text type="danger" @click="remove(row.id)">{{ t('common.delete') }}</el-button>
      </template>
    </el-table-column>
    <template #empty><span></span></template>
  </el-table>

  <el-empty v-if="!loading && skills.length === 0" :description="t('skills.noEntries')" />

  <el-dialog v-model="dialog" :title="editingSkillId ? t('skills.edit') : t('skills.add')" width="420px">
    <el-form :model="form" label-width="80px">
      <el-form-item :label="t('skills.columnSkill')">
        <el-input v-model="form.name" :placeholder="t('skills.namePlaceholder')" />
      </el-form-item>
      <el-form-item :label="t('skills.columnCategory')">
        <el-input v-model="form.category" :placeholder="t('skills.categoryPlaceholder')" />
      </el-form-item>
      <el-form-item :label="t('skills.columnProficiency')">
        <el-rate v-model="form.proficiency" :texts="proficiencyTexts" show-text />
        <el-button v-if="form.proficiency" size="small" text @click="clearProficiency">
          {{ t('skills.clearProficiency') }}
        </el-button>
      </el-form-item>
      <el-form-item v-if="editingSkillId" :label="t('skills.projectsUsed')">
        <el-select
          v-model="selectedProjectIds"
          multiple
          filterable
          :placeholder="t('skills.projectsUsedPlaceholder')"
          style="width: 100%"
        >
          <el-option v-for="p in projects" :key="p.id" :label="formatProjectLabel(p)" :value="p.id" />
        </el-select>
        <p class="dialog-hint project-hint">{{ t('skills.projectsUsedHint') }}</p>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="dialog = false">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" :loading="saving" @click="run(submit)">{{ editingSkillId ? t('common.save') : t('common.add') }}</el-button>
    </template>
  </el-dialog>

  <el-dialog v-model="csvDialog" :title="t('skills.importCsv')" width="480px">
    <p class="dialog-hint">{{ t('skills.csvImportHint') }}</p>
    <el-upload
      :auto-upload="false"
      :show-file-list="true"
      :limit="1"
      accept=".csv"
      :on-change="handleCsvFileChange"
    >
      <el-button size="small">{{ t('common.add') }}</el-button>
    </el-upload>
    <template #footer>
      <el-button @click="csvDialog = false">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" :loading="importingCsv" @click="submitCsvImport">{{ t('common.add') }}</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
:deep(.nowrap-col .cell) {
  white-space: nowrap;
}
.header-row {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
}

.header-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.header-actions .el-button + .el-button {
  margin-left: 0;
}

.dialog-hint {
  color: var(--ink-secondary);
  font-size: 0.85rem;
  margin-top: 0;
}

.project-hint {
  margin: 0.25rem 0 0;
  line-height: 1.4;
}

.sample-tag {
  margin-left: 0.4rem;
}

:deep(.row-highlight td) {
  background-color: var(--hover-wash);
  transition: background-color 2s ease;
}
</style>
