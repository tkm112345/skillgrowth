import { flushPromises, mount } from '@vue/test-utils'
import ElementPlus, { ElMessageBox } from 'element-plus'
import { afterEach, expect, it, vi } from 'vitest'

import { api } from '../api'
import { i18n } from '../i18n'
import Bookmarks from './Bookmarks.vue'

vi.mock('../api', () => ({
  api: { getBookmarks: vi.fn().mockResolvedValue([]), deleteBookmark: vi.fn() },
}))

afterEach(() => {
  vi.restoreAllMocks()
  vi.clearAllMocks()
})

it('stops before deleting a bookmark when cancelled', async () => {
  vi.spyOn(ElMessageBox, 'confirm').mockRejectedValue('cancel')
  const wrapper = mount(Bookmarks, { global: { plugins: [i18n, ElementPlus] } })
  await flushPromises()
  await wrapper.vm.remove(7)
  expect(api.deleteBookmark).not.toHaveBeenCalled()
  wrapper.unmount()
})
