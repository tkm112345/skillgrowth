<script setup>
import { ElMessage } from 'element-plus'
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import { api, NetworkError } from '../api'
import { confirmAction } from '../confirm'
import { tagStyle } from '../hue'
import { warnIfExtractionFailed } from '../llmError'
import { enqueue, newId } from '../offlineQueue'

const PAGE_SIZE = 50
const MAX_HIGHLIGHT_SEARCH_PAGES = 10

const { t, locale } = useI18n()
const router = useRouter()
const route = useRoute()
const entries = ref([])
const loading = ref(true)
const loadingMore = ref(false)
const hasMore = ref(false)
const learningByEvidenceId = ref({})
const selectedMonth = ref(null)
const monthBuckets = ref([])
const certificationsOnly = ref(false)
const highlightId = ref(route.query.highlight || null)

const dateDialogVisible = ref(false)
const dateDialogEntryId = ref(null)
const dateDialogValue = ref(null)
const savingDate = ref(false)

const submitting = ref(false)
const form = reactive({ activity_type: '', title: '', activity_date: '', notes: '' })
const certFile = ref(null)

const activityTypes = ref([])
const manageTypesVisible = ref(false)
const newTypeLabel = ref('')
const addingType = ref(false)
const editingTypeId = ref(null)
const draftTypeLabel = ref('')
const savingType = ref(false)

function typeDisplayLabel(type) {
  return type.translation_key ? t('learning.' + type.translation_key) : type.label
}

// A learning activity stores its type as the label text at creation time
// (not a foreign key), so look the type up by label to get its display name.
function learningTypeLabel(learning) {
  const type = activityTypes.value.find((candidate) => candidate.label === learning.activity_type)
  return type ? typeDisplayLabel(type) : learning.activity_type
}

const selectedTypeIsProtected = computed(
  () => activityTypes.value.find((type) => type.label === form.activity_type)?.is_protected ?? false
)

// The last list seen, so the add form still has its type choices offline
// (an offline-queued activity needs a type like any other).
const ACTIVITY_TYPES_CACHE_KEY = 'skillgrowth-activity-types'

async function loadActivityTypes() {
  try {
    activityTypes.value = await api.getActivityTypes()
    try {
      localStorage.setItem(ACTIVITY_TYPES_CACHE_KEY, JSON.stringify(activityTypes.value))
    } catch (e) {
      // cache is a convenience; ignore storage failures
    }
  } catch (e) {
    let cached = null
    try {
      cached = JSON.parse(localStorage.getItem(ACTIVITY_TYPES_CACHE_KEY))
    } catch (err) {
      // unreadable cache; fall through to rethrow
    }
    if (!(e instanceof NetworkError) || !cached) throw e
    activityTypes.value = cached
  }
  if (!activityTypes.value.some((type) => type.label === form.activity_type)) {
    form.activity_type = activityTypes.value[0]?.label ?? ''
  }
}

async function addActivityType() {
  const label = newTypeLabel.value.trim()
  if (!label) return
  addingType.value = true
  try {
    await api.addActivityType(label)
    newTypeLabel.value = ''
    await loadActivityTypes()
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    addingType.value = false
  }
}

function startEditType(type) {
  editingTypeId.value = type.id
  draftTypeLabel.value = type.label
}

function cancelEditType() {
  editingTypeId.value = null
}

async function saveTypeEdit(type) {
  const label = draftTypeLabel.value.trim()
  if (!label) return
  savingType.value = true
  try {
    await api.updateActivityType(type.id, label)
    editingTypeId.value = null
    await loadActivityTypes()
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    savingType.value = false
  }
}

async function removeType(type) {
  if (!(await confirmAction(t('learning.deleteTypeConfirm')))) return
  await api.deleteActivityType(type.id)
  await loadActivityTypes()
}

async function toggleTypeResumeInclusion(type) {
  const next = !type.include_in_resume
  type.include_in_resume = next
  try {
    await api.setActivityTypeResumeInclusion(type.id, next)
  } catch (e) {
    type.include_in_resume = !next
    ElMessage.error(e.message)
  }
}

const sourceLabelKeys = {
  certification: 'timeline.sourceCertification',
  checkin: 'timeline.sourceCheckin',
  education: 'timeline.sourceEducation',
  employment: 'timeline.sourceEmployment',
  project: 'timeline.sourceProject',
  learning_activity: 'timeline.sourceLearningActivity',
}

function sourceLabel(sourceType) {
  const key = sourceLabelKeys[sourceType]
  return key ? t(key) : sourceType
}

function selectedYearMonth() {
  if (!selectedMonth.value) return [null, null]
  const [year, month] = selectedMonth.value.split('-').map(Number)
  return [year, month]
}

async function reload() {
  const [year, month] = selectedYearMonth()
  const [page, learningList] = await Promise.all([api.getEvidence(PAGE_SIZE, 0, year, month), api.getLearning()])
  entries.value = page
  hasMore.value = page.length === PAGE_SIZE
  learningByEvidenceId.value = Object.fromEntries(learningList.map((l) => [l.evidence_id, l]))
}

async function loadMonths() {
  monthBuckets.value = await api.getEvidenceMonths()
}

function findHighlightedEntry() {
  return entries.value.find((entry) => learningByEvidenceId.value[entry.id]?.id === highlightId.value)
}

async function scrollToHighlightedEntry() {
  if (!highlightId.value) return
  for (let page = 0; !findHighlightedEntry() && hasMore.value && page < MAX_HIGHLIGHT_SEARCH_PAGES; page++) {
    await loadMore()
  }
  const target = findHighlightedEntry()
  if (!target) return
  await nextTick()
  document.getElementById(`evidence-entry-${target.id}`)?.scrollIntoView({ block: 'center' })
  setTimeout(() => (highlightId.value = null), 2000)
}

onMounted(async () => {
  try {
    await Promise.all([reload(), loadMonths(), loadActivityTypes()])
    await scrollToHighlightedEntry()
  } catch (e) {
    ElMessage.error(t('common.loadError'))
  } finally {
    loading.value = false
  }
})

watch(
  () => route.query.highlight,
  async (value) => {
    if (!value) return
    highlightId.value = value
    certificationsOnly.value = false
    if (selectedMonth.value) {
      selectedMonth.value = null
      await reload()
    }
    await scrollToHighlightedEntry()
  }
)

async function loadMore() {
  loadingMore.value = true
  try {
    const [year, month] = selectedYearMonth()
    const page = await api.getEvidence(PAGE_SIZE, entries.value.length, year, month)
    entries.value.push(...page)
    hasMore.value = page.length === PAGE_SIZE
  } catch (e) {
    ElMessage.error(t('common.loadError'))
  } finally {
    loadingMore.value = false
  }
}

function handleCertFileChange(uploadFile) {
  certFile.value = uploadFile.raw
}

function resetForm() {
  Object.assign(form, {
    activity_type: activityTypes.value[0]?.label ?? '',
    title: '',
    activity_date: '',
    notes: '',
  })
  certFile.value = null
}

async function submit() {
  submitting.value = true
  const payload = { ...form, id: newId(), captured_at: new Date().toISOString() }
  try {
    let warned = false
    if (certFile.value) {
      warned = warnIfExtractionFailed(await api.addImageEvidence(certFile.value), router)
    }
    const result = await api.addLearning(payload)
    warned = warned || warnIfExtractionFailed(result, router)
    resetForm()
    await Promise.all([reload(), loadMonths()])
    if (!warned) ElMessage.success(t('timeline.added'))
  } catch (e) {
    // A certificate image can't be held in the offline queue, so an
    // activity with one attached still fails here as before.
    if (e instanceof NetworkError && !certFile.value) {
      enqueue('learning', payload)
      resetForm()
      ElMessage.warning(t('offline.queued'))
      return
    }
    ElMessage.error(t('common.saveError'))
  } finally {
    submitting.value = false
  }
}

async function removeLearning(learningActivityId) {
  if (!(await confirmAction(t('timeline.confirmDeleteLearning')))) return
  try {
    await api.deleteLearning(learningActivityId)
    await reload()
  } catch (e) {
    ElMessage.error(t('common.deleteError'))
  }
}

// Entries mirrored from education/employment/project rows are owned by
// those rows, and ones with a learning activity go through removeLearning.
function canDeleteEntry(entry) {
  // deletable comes from the API: false while an education/employment/
  // project/learning row still owns the entry.
  return !learningByEvidenceId.value[entry.id] && entry.deletable
}

async function removeEntry(entry) {
  if (!(await confirmAction(t('timeline.confirmDeleteEntry')))) return
  try {
    await api.deleteEvidence(entry.id)
    ElMessage.success(t('timeline.deleted'))
    await Promise.all([reload(), loadMonths()])
  } catch (e) {
    ElMessage.error(e.status === 409 ? t('timeline.deleteRefused') : t('common.deleteError'))
  }
}

function openDateDialog(entry) {
  dateDialogEntryId.value = entry.id
  dateDialogValue.value = new Date(entry.created_at)
  dateDialogVisible.value = true
}

async function saveEntryDate() {
  if (!dateDialogValue.value) return
  savingDate.value = true
  try {
    await api.updateEvidenceDate(dateDialogEntryId.value, new Date(dateDialogValue.value).toISOString())
    dateDialogVisible.value = false
    ElMessage.success(t('timeline.dateUpdated'))
    await Promise.all([reload(), loadMonths()])
  } catch (e) {
    ElMessage.error(t('common.saveError'))
  } finally {
    savingDate.value = false
  }
}

async function toggleLearningResumeInclusion(learningActivity) {
  const next = !learningActivity.include_in_resume
  learningActivity.include_in_resume = next
  try {
    await api.setLearningResumeInclusion(learningActivity.id, next)
  } catch (e) {
    learningActivity.include_in_resume = !next
    ElMessage.error(t('timeline.resumeToggleError'))
  }
}

const formatDateTime = computed(() => (iso) => new Date(iso).toLocaleString(locale.value))
const formatDate = computed(() => (isoDate) => new Date(isoDate).toLocaleDateString(locale.value))

const certificationTypeLabel = computed(() => activityTypes.value.find((type) => type.is_protected)?.label ?? null)

const displayedEntries = computed(() => {
  if (!certificationsOnly.value) return entries.value
  return entries.value
    .filter((entry) => learningByEvidenceId.value[entry.id]?.activity_type === certificationTypeLabel.value)
    .slice()
    .sort((a, b) => {
      const dateA = learningByEvidenceId.value[a.id]?.activity_date || a.created_at
      const dateB = learningByEvidenceId.value[b.id]?.activity_date || b.created_at
      return new Date(dateB) - new Date(dateA)
    })
})

const groupedEntries = computed(() => {
  if (certificationsOnly.value) {
    return displayedEntries.value.length ? [{ key: 'certifications', label: null, items: displayedEntries.value }] : []
  }
  const formatMonth = new Intl.DateTimeFormat(locale.value, { year: 'numeric', month: 'long' })
  const groups = []
  const groupByKey = {}
  for (const entry of displayedEntries.value) {
    const date = new Date(entry.created_at)
    const key = `${date.getFullYear()}-${date.getMonth()}`
    let group = groupByKey[key]
    if (!group) {
      group = { key, label: formatMonth.format(date), items: [] }
      groupByKey[key] = group
      groups.push(group)
    }
    group.items.push(entry)
  }
  return groups
})

const monthGroups = computed(() => {
  const formatMonth = new Intl.DateTimeFormat(locale.value, { month: 'long' })
  const groupsByYear = {}
  const groups = []
  for (const bucket of monthBuckets.value) {
    let group = groupsByYear[bucket.year]
    if (!group) {
      group = { year: bucket.year, months: [] }
      groupsByYear[bucket.year] = group
      groups.push(group)
    }
    const label = formatMonth.format(new Date(bucket.year, bucket.month - 1, 1))
    group.months.push({
      key: `${bucket.year}-${String(bucket.month).padStart(2, '0')}`,
      label: `${label} (${bucket.count})`,
    })
  }
  return groups
})
</script>

<template>
  <h1 class="page-title">{{ t('timeline.title') }}</h1>
  <p class="page-subtitle">{{ t('timeline.subtitle') }}</p>

  <el-card shadow="never" class="chart-card accent-aqua">
    <template #header>{{ t('timeline.addHeader') }}</template>
    <el-form :model="form" label-position="top">
      <el-form-item :label="t('learning.type')">
        <el-select v-model="form.activity_type">
          <el-option v-for="type in activityTypes" :key="type.id" :label="typeDisplayLabel(type)" :value="type.label" />
        </el-select>
        <el-button size="small" text @click="manageTypesVisible = true">{{ t('learning.manageTypes') }}</el-button>
      </el-form-item>
      <el-form-item :label="t('learning.titleLabel')">
        <el-input v-model="form.title" :placeholder="t('learning.titlePlaceholder')" />
      </el-form-item>
      <el-form-item :label="t('learning.date')">
        <el-date-picker v-model="form.activity_date" value-format="YYYY-MM-DD" />
      </el-form-item>
      <el-form-item :label="t('learning.notes')">
        <el-input v-model="form.notes" type="textarea" :rows="2" />
      </el-form-item>
      <el-form-item v-if="selectedTypeIsProtected" :label="t('learning.certImage')">
        <el-upload
          :auto-upload="false"
          :show-file-list="true"
          :limit="1"
          accept="image/*,.pdf"
          :on-change="handleCertFileChange"
        >
          <el-button size="small">{{ t('common.add') }}</el-button>
          <template #tip><div class="upload-hint">{{ t('learning.certImageHint') }}</div></template>
        </el-upload>
      </el-form-item>
    </el-form>
    <el-button type="primary" :loading="submitting" @click="submit">{{ t('common.add') }}</el-button>
  </el-card>

  <el-select
    v-if="monthGroups.length"
    v-model="selectedMonth"
    clearable
    :placeholder="t('timeline.jumpToMonth')"
    :aria-label="t('timeline.jumpToMonth')"
    class="month-jump"
    @change="reload"
  >
    <el-option-group v-for="group in monthGroups" :key="group.year" :label="String(group.year)">
      <el-option v-for="m in group.months" :key="m.key" :label="m.label" :value="m.key" />
    </el-option-group>
  </el-select>

  <el-checkbox v-if="certificationTypeLabel" v-model="certificationsOnly" class="cert-only-toggle">
    {{ t('timeline.certificationsOnly') }}
  </el-checkbox>

  <div v-loading="loading">
    <div v-for="group in groupedEntries" :key="group.key" class="month-group">
      <h2 v-if="group.label" class="month-heading">{{ group.label }}</h2>
      <el-timeline>
        <el-timeline-item
          v-for="entry in group.items"
          :key="entry.id"
          :timestamp="formatDateTime(entry.created_at)"
        >
          <el-card
            :id="`evidence-entry-${entry.id}`"
            shadow="never"
            :class="{ 'entry-highlight': entry.id === highlightId }"
          >
            <div class="entry-header">
              <div class="entry-header-tags">
                <el-tag size="small" :style="tagStyle(entry.source_type)" plain>{{ sourceLabel(entry.source_type) }}</el-tag>
                <el-tag v-if="entry.is_sample" size="small" type="info" plain>{{ t('common.sampleBadge') }}</el-tag>
              </div>
              <div class="entry-header-actions">
                <el-button size="small" text @click="openDateDialog(entry)">
                  {{ t('timeline.changeDate') }}
                </el-button>
                <el-button
                  v-if="learningByEvidenceId[entry.id]"
                  size="small"
                  text
                  type="danger"
                  @click="removeLearning(learningByEvidenceId[entry.id].id)"
                >
                  {{ t('common.delete') }}
                </el-button>
                <el-button v-else-if="canDeleteEntry(entry)" size="small" text type="danger" @click="removeEntry(entry)">
                  {{ t('common.delete') }}
                </el-button>
              </div>
            </div>
            <div v-if="learningByEvidenceId[entry.id]" class="entry-learning">
              <p class="entry-learning-type">{{ learningTypeLabel(learningByEvidenceId[entry.id]) }}</p>
              <p class="entry-learning-title">{{ learningByEvidenceId[entry.id].title }}</p>
              <p v-if="learningByEvidenceId[entry.id].notes" class="entry-text">{{ learningByEvidenceId[entry.id].notes }}</p>
            </div>
            <p v-else class="entry-text">{{ entry.raw_input || t('timeline.image') }}</p>
            <p v-if="learningByEvidenceId[entry.id]?.activity_date" class="entry-activity-date">
              {{ t('timeline.activityDate', { date: formatDate(learningByEvidenceId[entry.id].activity_date) }) }}
            </p>
            <div
              v-if="learningByEvidenceId[entry.id]?.activity_type === certificationTypeLabel"
              class="entry-resume-toggle"
            >
              <span>{{ t('timeline.includeInResume') }}</span>
              <el-switch
                :model-value="learningByEvidenceId[entry.id].include_in_resume"
                size="small"
                @change="toggleLearningResumeInclusion(learningByEvidenceId[entry.id])"
              />
            </div>
          </el-card>
        </el-timeline-item>
      </el-timeline>
    </div>
  </div>

  <el-button v-if="hasMore" :loading="loadingMore" @click="loadMore" class="load-more-btn">
    {{ t('timeline.loadMore') }}
  </el-button>

  <el-empty v-if="!loading && displayedEntries.length === 0" :description="t('timeline.noEntries')" />

  <el-dialog v-model="dateDialogVisible" :title="t('timeline.changeDateTitle')" width="min(420px, 92vw)">
    <el-date-picker v-model="dateDialogValue" type="datetime" :clearable="false" style="width: 100%" />
    <template #footer>
      <el-button @click="dateDialogVisible = false">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" :loading="savingDate" @click="saveEntryDate">{{ t('common.save') }}</el-button>
    </template>
  </el-dialog>

  <el-dialog v-model="manageTypesVisible" :title="t('learning.manageTypes')" width="min(420px, 92vw)">
    <div v-for="type in activityTypes" :key="type.id" class="type-row-group">
      <div class="type-row">
        <template v-if="editingTypeId === type.id">
          <el-input v-model="draftTypeLabel" size="small" />
          <el-button size="small" @click="cancelEditType">{{ t('common.cancel') }}</el-button>
          <el-button size="small" type="primary" :loading="savingType" @click="saveTypeEdit(type)">
            {{ t('common.save') }}
          </el-button>
        </template>
        <template v-else>
          <span class="type-row-label" :class="{ 'type-row-label-compact': type.is_protected }">
            {{ typeDisplayLabel(type) }}
          </span>
          <template v-if="type.is_protected">
            <span class="type-row-hint">{{ t('learning.protectedTypeHint') }}</span>
          </template>
          <template v-else>
            <el-button size="small" text @click="startEditType(type)">{{ t('common.edit') }}</el-button>
            <el-button size="small" text type="danger" @click="removeType(type)">{{ t('common.delete') }}</el-button>
          </template>
        </template>
      </div>
      <div v-if="!type.is_protected && editingTypeId !== type.id" class="type-resume-toggle">
        <el-switch :model-value="type.include_in_resume" size="small" @change="toggleTypeResumeInclusion(type)" />
        <span>{{ t('learning.typeIncludeInResume') }}</span>
      </div>
    </div>
    <div class="type-row-group">
      <div class="type-row">
        <el-input
          v-model="newTypeLabel"
          size="small"
          :placeholder="t('learning.typeLabelPlaceholder')"
          @keyup.enter="addActivityType"
        />
        <el-button size="small" type="primary" :loading="addingType" @click="addActivityType">
          {{ t('common.add') }}
        </el-button>
      </div>
    </div>
    <template #footer><el-button @click="manageTypesVisible = false">{{ t('common.close') }}</el-button></template>
  </el-dialog>
</template>

<style scoped>
.upload-hint {
  color: var(--ink-secondary);
  font-size: 0.8rem;
}

.type-row-group {
  padding: 0.4rem 0;
}

.type-row-group + .type-row-group {
  border-top: 1px solid var(--border);
}

.type-row {
  display: flex;
  align-items: flex-start;
  gap: 0.5rem;
}

.type-resume-toggle {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  margin-top: 0.3rem;
  font-size: 0.78rem;
  color: var(--ink-secondary);
}

.type-row-label {
  flex: 1;
  line-height: 24px;
}

/* The protected (certification) row pairs the label with a full
   sentence, not a couple of buttons — letting the label grow the same
   way it does elsewhere squeezes that sentence into whatever's left,
   instead of giving it the room it needs to wrap normally. */
.type-row-label-compact {
  flex: 0 0 auto;
}

.type-row-hint {
  flex: 1;
  color: var(--ink-secondary);
  font-size: 0.8rem;
  line-height: 1.4;
}

.chart-card {
  margin-bottom: 1.5rem;
}

.month-jump {
  display: block;
  margin-bottom: 1rem;
  width: 220px;
}

.cert-only-toggle {
  display: block;
  margin-bottom: 1rem;
}

.entry-text {
  white-space: pre-line;
}

.entry-learning p {
  margin: 0.25rem 0 0;
}

.entry-learning-type {
  color: var(--ink-secondary);
  font-size: 0.85rem;
}

.entry-learning-title {
  font-weight: 600;
}

.entry-activity-date {
  color: var(--ink-secondary);
  font-size: 0.85rem;
  margin: 0.25rem 0 0;
}

.entry-resume-toggle {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin-top: 0.5rem;
  font-size: 0.85rem;
  color: var(--ink-secondary);
}

.month-group + .month-group {
  margin-top: 1rem;
}

.month-heading {
  font-size: 1rem;
  font-weight: 600;
  color: var(--ink-secondary);
  margin: 0 0 0.5rem;
}

.entry-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 0.25rem;
}

.entry-header-actions {
  display: flex;
  align-items: center;
}

.entry-header-tags {
  display: flex;
  align-items: center;
  gap: 0.4rem;
}

.load-more-btn {
  display: block;
  margin: 0.5rem auto 0;
}

.entry-highlight {
  background-color: var(--hover-wash);
  transition: background-color 2s ease;
}
</style>
