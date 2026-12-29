import { ElMessageBox } from 'element-plus'
import { describe, expect, it, vi } from 'vitest'

import { confirmAction, confirmWithInput } from './confirm'
import { i18n } from './i18n'

vi.mock('element-plus', () => ({
  ElMessageBox: { confirm: vi.fn(), prompt: vi.fn() },
}))

describe('confirmAction', () => {
  it('keeps the translated title and options when confirming', async () => {
    ElMessageBox.confirm.mockResolvedValueOnce('confirm')
    const options = { type: 'warning' }
    await expect(confirmAction('Delete?', options)).resolves.toBe(true)
    expect(ElMessageBox.confirm).toHaveBeenCalledWith('Delete?', i18n.global.t('profile.confirm'), options)
  })

  it.each(['cancel', 'close'])('stops on %s', async (reason) => {
    ElMessageBox.confirm.mockRejectedValueOnce(reason)
    await expect(confirmAction('Delete?')).resolves.toBe(false)
  })

  it('propagates unexpected errors', async () => {
    const error = new Error('dialog failed')
    ElMessageBox.confirm.mockRejectedValueOnce(error)
    await expect(confirmAction('Delete?')).rejects.toBe(error)
  })
})

it('keeps the input validation options and stops when the prompt is cancelled', async () => {
  ElMessageBox.prompt.mockRejectedValueOnce('cancel')
  const options = { inputPattern: /^RESET$/ }
  await expect(confirmWithInput('Type RESET', options)).resolves.toBe(false)
  expect(ElMessageBox.prompt).toHaveBeenCalledWith('Type RESET', i18n.global.t('profile.confirm'), options)
})
