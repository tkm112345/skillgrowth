import { describe, expect, it, vi } from 'vitest'
import { ElMessageBox } from 'element-plus'
import { confirmAction, confirmByTyping } from './confirm.js'

vi.mock('element-plus', () => ({ ElMessageBox: { confirm: vi.fn(), prompt: vi.fn() } }))

describe('confirmAction', () => {
  it('resolves true when the user confirms', async () => {
    ElMessageBox.confirm.mockResolvedValueOnce('confirm')
    await expect(confirmAction('Delete?', 'Confirm')).resolves.toBe(true)
    expect(ElMessageBox.confirm).toHaveBeenCalledWith('Delete?', 'Confirm', undefined)
  })

  it.each(['cancel', 'close'])('resolves false when the dialog is %s-ed', async (action) => {
    ElMessageBox.confirm.mockRejectedValueOnce(action)
    await expect(confirmAction('Delete?', 'Confirm')).resolves.toBe(false)
  })

  it('rethrows anything that is not a cancel', async () => {
    ElMessageBox.confirm.mockRejectedValueOnce(new Error('boom'))
    await expect(confirmAction('Delete?', 'Confirm')).rejects.toThrow('boom')
  })
})

describe('confirmByTyping', () => {
  it('resolves true when the user types the text and confirms', async () => {
    const options = { inputPattern: /^RESET$/ }
    ElMessageBox.prompt.mockResolvedValueOnce({ value: 'RESET', action: 'confirm' })
    await expect(confirmByTyping('Type RESET', 'Confirm', options)).resolves.toBe(true)
    expect(ElMessageBox.prompt).toHaveBeenCalledWith('Type RESET', 'Confirm', options)
  })

  it.each(['cancel', 'close'])('resolves false when the dialog is %s-ed', async (action) => {
    ElMessageBox.prompt.mockRejectedValueOnce(action)
    await expect(confirmByTyping('Type RESET', 'Confirm')).resolves.toBe(false)
  })

  it('rethrows anything that is not a cancel', async () => {
    ElMessageBox.prompt.mockRejectedValueOnce(new Error('boom'))
    await expect(confirmByTyping('Type RESET', 'Confirm')).rejects.toThrow('boom')
  })
})
