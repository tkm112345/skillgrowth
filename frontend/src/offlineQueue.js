import { ref } from 'vue'

import { api, NetworkError } from './api'

// Submissions made while the server is unreachable (on the go, outside
// Tailscale coverage) wait here and are replayed in order once it's back.
// Each body carries a client-generated id, so a replay whose response was
// lost is deduplicated server-side instead of filed twice.
const STORAGE_KEY = 'skillgrowth-offline-queue'
// Rejected outright on replay (e.g. a 422) — kept rather than discarded,
// since each one is something the user wrote.
const FAILED_STORAGE_KEY = 'skillgrowth-offline-queue-failed'
const RETRY_INTERVAL_MS = 60 * 1000
// Auth and throttling errors are about the moment, not the entry itself.
const RETRYABLE_STATUSES = new Set([401, 403, 408, 429])

const SENDERS = {
  evidence: (body) =>
    api.addTextEvidence(body.source_type, body.text, { id: body.id, captured_at: body.captured_at }),
  learning: (body) => api.addLearning(body),
  bookmark: (body) => api.addBookmark(body),
}

function load(key) {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? []
  } catch (e) {
    return []
  }
}

function save(key, items) {
  try {
    localStorage.setItem(key, JSON.stringify(items))
  } catch (e) {
    // storage full or blocked; nothing more we can do here
  }
}

export const pendingCount = ref(load(STORAGE_KEY).length)

function saveQueue(items) {
  save(STORAGE_KEY, items)
  pendingCount.value = items.length
}

// crypto.randomUUID only exists in secure contexts; plain-HTTP LAN access
// still gets a v4 UUID from getRandomValues, which has no such restriction.
export function newId() {
  if (crypto.randomUUID) return crypto.randomUUID()
  const b = crypto.getRandomValues(new Uint8Array(16))
  b[6] = (b[6] & 0x0f) | 0x40
  b[8] = (b[8] & 0x3f) | 0x80
  const h = [...b].map((x) => x.toString(16).padStart(2, '0')).join('')
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`
}

export function enqueue(kind, body) {
  saveQueue([...load(STORAGE_KEY), { kind, body }])
}

function isPermanentFailure(e) {
  return !(e instanceof NetworkError) && e.status >= 400 && e.status < 500 && !RETRYABLE_STATUSES.has(e.status)
}

async function run() {
  let sent = 0
  let failed = 0
  for (;;) {
    const [item] = load(STORAGE_KEY)
    if (!item) break
    try {
      await SENDERS[item.kind](item.body)
      sent++
    } catch (e) {
      if (!isPermanentFailure(e)) break
      save(FAILED_STORAGE_KEY, [...load(FAILED_STORAGE_KEY), item])
      failed++
    }
    // Re-read rather than reuse the snapshot: something may have been
    // enqueued while the request was in flight.
    saveQueue(load(STORAGE_KEY).slice(1))
  }
  return { sent, failed }
}

let inFlight = null

export function flush() {
  if (!inFlight) inFlight = run().finally(() => (inFlight = null))
  return inFlight
}

export function startAutoFlush(onResult) {
  const attempt = async () => {
    if (pendingCount.value === 0) return
    const result = await flush()
    if (result.sent || result.failed) onResult(result)
  }
  attempt()
  window.addEventListener('online', attempt)
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') attempt()
  })
  setInterval(attempt, RETRY_INTERVAL_MS)
  return attempt
}
