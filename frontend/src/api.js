// Thrown when the server couldn't be reached at all (fetch itself rejects),
// as opposed to an error response — the offline queue (offlineQueue.js)
// only holds on to a submission in this case.
export class NetworkError extends Error {}

async function request(path, options = {}) {
  let res
  try {
    res = await fetch(`/api${path}`, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
    })
  } catch (e) {
    throw new NetworkError(e.message)
  }
  if (!res.ok) {
    const err = new Error(await errorMessage(res))
    err.status = res.status
    throw err
  }
  return res.status === 204 ? null : res.json()
}

async function errorMessage(res) {
  try {
    const body = await res.json()
    if (body.detail) return typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
  } catch (e) {
    // response body wasn't JSON (or was empty); fall through to the generic message
  }
  return `API error ${res.status}`
}

async function requestForm(path, form) {
  const res = await fetch(`/api${path}`, { method: 'POST', body: form })
  if (!res.ok) {
    throw new Error(await errorMessage(res))
  }
  return res.json()
}

async function requestBlob(path, options = {}) {
  const res = await fetch(`/api${path}`, options)
  if (!res.ok) {
    throw new Error(await errorMessage(res))
  }
  return res.blob()
}

function browserTimeZone() {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
}

export const api = {
  getSkills: () => request('/skills'),
  addSkill: (name, category, proficiency) =>
    request('/skills', { method: 'POST', body: JSON.stringify({ name, category, proficiency }) }),
  updateSkill: (id, name, category, proficiency) =>
    request(`/skills/${id}`, { method: 'PUT', body: JSON.stringify({ name, category, proficiency }) }),
  setSkillResumeInclusion: (id, includeInResume) =>
    request(`/skills/${id}/resume-inclusion`, {
      method: 'PUT',
      body: JSON.stringify({ include_in_resume: includeInResume }),
    }),
  deleteSkill: (id) => request(`/skills/${id}`, { method: 'DELETE' }),
  importSkillsCsv: (file) => {
    const form = new FormData()
    form.append('file', file)
    return requestForm('/skills/import-csv', form)
  },
  getSkillActionCounts: () => request('/skills/action-counts'),
  getSkill: (id) => request(`/skills/${id}`),
  getSkillProjects: (id) => request(`/skills/${id}/projects`),
  setSkillProjects: (id, projectIds) =>
    request(`/skills/${id}/projects`, { method: 'PUT', body: JSON.stringify({ project_ids: projectIds }) }),

  // tz: the browser's time zone, so the server cuts months where the feed's
  // headings (grouped in local time) do.
  getEvidence: (limit = 50, offset = 0, year = null, month = null) => {
    const params = new URLSearchParams({ limit, offset, tz: browserTimeZone() })
    if (year != null) params.set('year', year)
    if (month != null) params.set('month', month)
    return request(`/evidence?${params.toString()}`)
  },
  getEvidenceMonths: () => request(`/evidence/months?${new URLSearchParams({ tz: browserTimeZone() })}`),
  deleteEvidence: (id) => request(`/evidence/${id}`, { method: 'DELETE' }),
  updateEvidenceDate: (id, createdAt) =>
    request(`/evidence/${id}`, { method: 'PATCH', body: JSON.stringify({ created_at: createdAt }) }),
  addTextEvidence: (sourceType, text, extra = {}) =>
    request('/evidence/text', {
      method: 'POST',
      body: JSON.stringify({ source_type: sourceType, text, ...extra }),
    }),
  addImageEvidence: (file) => {
    const form = new FormData()
    form.append('source_type', 'certification')
    form.append('file', file)
    return requestForm('/evidence/image', form)
  },

  getExports: (limit = 20, offset = 0) => request(`/export?limit=${limit}&offset=${offset}`),
  generateExport: () => request('/export', { method: 'POST' }),
  updateExport: (id, content) =>
    request(`/export/${id}`, { method: 'PUT', body: JSON.stringify({ content }) }),

  getResumeTemplates: () => request('/resume-templates'),
  uploadResumeTemplate: (name, file) => {
    const form = new FormData()
    form.append('name', name)
    form.append('file', file)
    return requestForm('/resume-templates', form)
  },
  updateResumeTemplate: (id, payload) =>
    request(`/resume-templates/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteResumeTemplate: (id) => request(`/resume-templates/${id}`, { method: 'DELETE' }),
  generateResumeDocx: (id) => requestBlob(`/resume-templates/${id}/generate`, { method: 'POST' }),

  getResumeMdTemplates: () => request('/resume-md-templates'),
  uploadResumeMdTemplate: (name, file) => {
    const form = new FormData()
    form.append('name', name)
    form.append('file', file)
    return requestForm('/resume-md-templates', form)
  },
  updateResumeMdTemplate: (id, payload) =>
    request(`/resume-md-templates/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteResumeMdTemplate: (id) => request(`/resume-md-templates/${id}`, { method: 'DELETE' }),
  generateResumeMarkdownFromTemplate: (id) =>
    requestBlob(`/resume-md-templates/${id}/generate`, { method: 'POST' }),

  getPersonalInfo: () => request('/personal-info'),
  updatePersonalInfo: (payload) =>
    request('/personal-info', { method: 'PUT', body: JSON.stringify(payload) }),
  uploadPersonalInfoPhoto: (file) => {
    const form = new FormData()
    form.append('file', file)
    return requestForm('/personal-info/photo', form)
  },
  deletePersonalInfoPhoto: () => request('/personal-info/photo', { method: 'DELETE' }),

  getRirekishoTemplates: () => request('/rirekisho-templates'),
  uploadRirekishoTemplate: (name, file) => {
    const form = new FormData()
    form.append('name', name)
    form.append('file', file)
    return requestForm('/rirekisho-templates', form)
  },
  updateRirekishoTemplate: (id, payload) =>
    request(`/rirekisho-templates/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteRirekishoTemplate: (id) => request(`/rirekisho-templates/${id}`, { method: 'DELETE' }),
  generateRirekishoDocx: (id) => requestBlob(`/rirekisho-templates/${id}/generate`, { method: 'POST' }),

  getSelfPRs: (limit = 20, offset = 0) => request(`/self-pr?limit=${limit}&offset=${offset}`),
  addSelfPR: (content) => request('/self-pr', { method: 'POST', body: JSON.stringify({ content }) }),
  updateSelfPR: (id, content) =>
    request(`/self-pr/${id}`, { method: 'PUT', body: JSON.stringify({ content }) }),
  selectSelfPR: (id) => request(`/self-pr/${id}/select`, { method: 'PUT' }),
  deleteSelfPR: (id) => request(`/self-pr/${id}`, { method: 'DELETE' }),

  getConsultSessions: (limit = 20, offset = 0) =>
    request(`/consult/sessions?limit=${limit}&offset=${offset}`),
  createConsultSession: (targetIndustry, agentId) =>
    request('/consult/sessions', {
      method: 'POST',
      body: JSON.stringify({ target_industry: targetIndustry || null, agent_id: agentId || null }),
    }),
  getConsultAgents: () => request('/extensions/agents'),
  getExtensions: () => request('/extensions'),
  setExtensionEnabled: (id, enabled) =>
    request(`/extensions/${id}`, { method: 'PUT', body: JSON.stringify({ enabled }) }),
  getConsultSession: (id) => request(`/consult/sessions/${id}`),
  deleteConsultSession: (id) => request(`/consult/sessions/${id}`, { method: 'DELETE' }),
  getConsultMessages: (sessionId) => request(`/consult/sessions/${sessionId}/messages`),
  sendConsultMessage: (sessionId, content, locale) =>
    request(`/consult/sessions/${sessionId}/messages`, {
      method: 'POST',
      body: JSON.stringify({ content, locale }),
    }),

  gapCheck: (jobDescription) =>
    request('/ai/gap-check', {
      method: 'POST',
      body: JSON.stringify({ job_description: jobDescription }),
    }),
  getGrowthGuidance: () => request('/ai/growth-guidance', { method: 'POST' }),

  getSettings: () => request('/settings'),
  updateSettings: (payload) =>
    request('/settings', { method: 'PUT', body: JSON.stringify(payload) }),
  testSettings: (payload) =>
    request('/settings/test', { method: 'POST', body: JSON.stringify(payload) }),
  getBackup: () => request('/backup/export'),
  importBackup: (data) => request('/backup/import', { method: 'POST', body: JSON.stringify(data) }),
  loadSampleData: () => request('/backup/load-sample', { method: 'POST' }),
  resetSampleData: () => request('/backup/reset-sample', { method: 'POST' }),
  resetAllData: () => request('/backup/reset-all', { method: 'POST' }),

  getGoals: () => request('/goals'),
  updateGoal: (horizon, description) =>
    request(`/goals/${horizon}`, {
      method: 'PUT',
      body: JSON.stringify({ horizon, description }),
    }),
  setGoalResumeInclusion: (horizon, includeInResume) =>
    request(`/goals/${horizon}/resume-inclusion`, {
      method: 'PUT',
      body: JSON.stringify({ include_in_resume: includeInResume }),
    }),
  getGoalHistory: (horizon, limit = 5, offset = 0) =>
    request(`/goals/history?horizon=${horizon}&limit=${limit}&offset=${offset}`),

  getVision: () => request('/vision'),
  updateVision: (content) =>
    request('/vision', {
      method: 'PUT',
      body: JSON.stringify({ content }),
    }),
  setVisionResumeInclusion: (includeInResume) =>
    request('/vision/resume-inclusion', {
      method: 'PUT',
      body: JSON.stringify({ include_in_resume: includeInResume }),
    }),

  getPersonalValues: () => request('/personal-values'),
  updatePersonalValues: (content) =>
    request('/personal-values', {
      method: 'PUT',
      body: JSON.stringify({ content }),
    }),
  setPersonalValuesResumeInclusion: (includeInResume) =>
    request('/personal-values/resume-inclusion', {
      method: 'PUT',
      body: JSON.stringify({ include_in_resume: includeInResume }),
    }),

  getSelfFeedback: (limit = 50, offset = 0) =>
    request(`/self-feedback?limit=${limit}&offset=${offset}`),
  addSelfFeedback: (payload) =>
    request('/self-feedback', { method: 'POST', body: JSON.stringify(payload) }),
  updateSelfFeedback: (id, payload) =>
    request(`/self-feedback/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteSelfFeedback: (id) => request(`/self-feedback/${id}`, { method: 'DELETE' }),

  getEducation: () => request('/profile/education'),
  addEducation: (payload) =>
    request('/profile/education', { method: 'POST', body: JSON.stringify(payload) }),
  updateEducation: (id, payload) =>
    request(`/profile/education/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteEducation: (id) => request(`/profile/education/${id}`, { method: 'DELETE' }),

  getEmployment: () => request('/profile/employment'),
  addEmployment: (payload) =>
    request('/profile/employment', { method: 'POST', body: JSON.stringify(payload) }),
  updateEmployment: (id, payload) =>
    request(`/profile/employment/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteEmployment: (id) => request(`/profile/employment/${id}`, { method: 'DELETE' }),

  getProjects: () => request('/profile/projects'),
  addProject: (payload) =>
    request('/profile/projects', { method: 'POST', body: JSON.stringify(payload) }),
  updateProject: (id, payload) =>
    request(`/profile/projects/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteProject: (id) => request(`/profile/projects/${id}`, { method: 'DELETE' }),

  getLinks: () => request('/profile/links'),
  addLink: (label, url) =>
    request('/profile/links', { method: 'POST', body: JSON.stringify({ label, url }) }),
  deleteLink: (id) => request(`/profile/links/${id}`, { method: 'DELETE' }),
  setLinkResumeInclusion: (id, includeInResume) =>
    request(`/profile/links/${id}/resume-inclusion`, {
      method: 'PUT',
      body: JSON.stringify({ include_in_resume: includeInResume }),
    }),

  getLearning: () => request('/learning'),
  addLearning: (payload) => request('/learning', { method: 'POST', body: JSON.stringify(payload) }),
  updateLearning: (id, payload) => request(`/learning/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteLearning: (id) => request(`/learning/${id}`, { method: 'DELETE' }),
  setLearningResumeInclusion: (id, includeInResume) =>
    request(`/learning/${id}/resume-inclusion`, {
      method: 'PUT',
      body: JSON.stringify({ include_in_resume: includeInResume }),
    }),

  getActivityTypes: () => request('/learning/types'),
  addActivityType: (label) => request('/learning/types', { method: 'POST', body: JSON.stringify({ label }) }),
  updateActivityType: (id, label) =>
    request(`/learning/types/${id}`, { method: 'PUT', body: JSON.stringify({ label }) }),
  deleteActivityType: (id) => request(`/learning/types/${id}`, { method: 'DELETE' }),
  setActivityTypeResumeInclusion: (id, includeInResume) =>
    request(`/learning/types/${id}/resume-inclusion`, {
      method: 'PUT',
      body: JSON.stringify({ include_in_resume: includeInResume }),
    }),

  getPlannedCertifications: () => request('/planned-certifications'),
  addPlannedCertification: (payload) =>
    request('/planned-certifications', { method: 'POST', body: JSON.stringify(payload) }),
  updatePlannedCertification: (id, payload) =>
    request(`/planned-certifications/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deletePlannedCertification: (id) => request(`/planned-certifications/${id}`, { method: 'DELETE' }),
  promotePlannedCertification: (id, payload) =>
    request(`/planned-certifications/${id}/promote`, { method: 'POST', body: JSON.stringify(payload) }),

  getBookmarks: () => request('/bookmarks'),
  addBookmark: (payload) => request('/bookmarks', { method: 'POST', body: JSON.stringify(payload) }),
  updateBookmark: (id, payload) =>
    request(`/bookmarks/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteBookmark: (id) => request(`/bookmarks/${id}`, { method: 'DELETE' }),

  getPortfolioItems: () => request('/portfolio'),
  getPortfolioItem: (id) => request(`/portfolio/${id}`),
  createPortfolioItem: (payload) =>
    request('/portfolio', { method: 'POST', body: JSON.stringify(payload) }),
  updatePortfolioItem: (id, payload) =>
    request(`/portfolio/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deletePortfolioItem: (id) => request(`/portfolio/${id}`, { method: 'DELETE' }),
  addPortfolioLink: (itemId, label, url) =>
    request(`/portfolio/${itemId}/links`, { method: 'POST', body: JSON.stringify({ label, url }) }),
  deletePortfolioLink: (linkId) => request(`/portfolio/links/${linkId}`, { method: 'DELETE' }),
  uploadPortfolioFiles: (itemId, fileList) => {
    const form = new FormData()
    fileList.forEach((f) => form.append('files', f))
    return requestForm(`/portfolio/${itemId}/files`, form)
  },
  deletePortfolioFile: (fileId) => request(`/portfolio/files/${fileId}`, { method: 'DELETE' }),
  downloadPortfolioFile: (fileId) => requestBlob(`/portfolio/files/${fileId}/download`),

  extractResume: (file) => {
    const form = new FormData()
    form.append('file', file)
    return requestForm('/resume-import/extract', form)
  },
  linkResumeSkill: (projectId, name, category) =>
    request('/resume-import/link-skill', {
      method: 'POST',
      body: JSON.stringify({ project_id: projectId, name, category }),
    }),

  search: (q) => request(`/search?q=${encodeURIComponent(q)}`),

  getGraph: () => request('/graph'),
}
