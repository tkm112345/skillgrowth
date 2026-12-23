import { beforeEach, describe, expect, it, vi } from 'vitest'

// The queue sends through api.js; mock it so each test decides whether the
// "server" is reachable, accepts, or rejects a replayed submission.
vi.mock('./api', () => {
  class NetworkError extends Error {}
  return {
    NetworkError,
    api: { addTextEvidence: vi.fn(), addLearning: vi.fn(), addBookmark: vi.fn() },
  }
})

const { api, NetworkError } = await import('./api')
const { enqueue, flush, newId, pendingCount } = await import('./offlineQueue')

function httpError(status) {
  const e = new Error(`API error ${status}`)
  e.status = status
  return e
}

beforeEach(() => {
  localStorage.clear()
  pendingCount.value = 0
  vi.clearAllMocks()
})

describe('offline queue', () => {
  it('replays queued entries in order and empties the queue', async () => {
    const order = []
    api.addBookmark.mockImplementation(async (body) => order.push(body.title))
    enqueue('bookmark', { title: 'first' })
    enqueue('bookmark', { title: 'second' })
    expect(pendingCount.value).toBe(2)

    expect(await flush()).toEqual({ sent: 2, failed: 0 })
    expect(order).toEqual(['first', 'second'])
    expect(pendingCount.value).toBe(0)
  })

  it('keeps everything when the server is still unreachable', async () => {
    api.addLearning.mockRejectedValue(new NetworkError('Failed to fetch'))
    enqueue('learning', { title: 'a' })
    enqueue('learning', { title: 'b' })

    expect(await flush()).toEqual({ sent: 0, failed: 0 })
    expect(pendingCount.value).toBe(2)
  })

  it('keeps entries on auth and server errors, to retry later', async () => {
    api.addBookmark.mockRejectedValueOnce(httpError(401)).mockRejectedValueOnce(httpError(503))
    enqueue('bookmark', { title: 'a' })

    await flush()
    await flush()
    expect(pendingCount.value).toBe(1)
  })

  it('moves a rejected entry aside and carries on with the rest', async () => {
    api.addBookmark.mockRejectedValueOnce(httpError(422)).mockResolvedValueOnce({})
    enqueue('bookmark', { title: 'bad' })
    enqueue('bookmark', { title: 'good' })

    expect(await flush()).toEqual({ sent: 1, failed: 1 })
    expect(pendingCount.value).toBe(0)
    expect(JSON.parse(localStorage.getItem('skillgrowth-offline-queue-failed'))).toEqual([
      { kind: 'bookmark', body: { title: 'bad' } },
    ])
  })

  it('sends a check-in with its client id and capture time', async () => {
    api.addTextEvidence.mockResolvedValue({})
    enqueue('evidence', { source_type: 'checkin', text: 'hi', id: 'x', captured_at: 't' })

    await flush()
    expect(api.addTextEvidence).toHaveBeenCalledWith('checkin', 'hi', { id: 'x', captured_at: 't' })
  })
})

describe('newId', () => {
  it('falls back to a v4 UUID without crypto.randomUUID', () => {
    const original = crypto.randomUUID
    Object.defineProperty(crypto, 'randomUUID', { value: undefined, configurable: true })
    try {
      expect(newId()).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/)
    } finally {
      Object.defineProperty(crypto, 'randomUUID', { value: original, configurable: true })
    }
  })
})
