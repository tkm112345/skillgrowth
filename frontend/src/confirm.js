import { ElMessageBox } from 'element-plus'

import { i18n } from './i18n'

export function confirmAction(message, options) {
  return accepted(ElMessageBox.confirm(message, i18n.global.t('profile.confirm'), options))
}

export function confirmWithInput(message, options) {
  return accepted(ElMessageBox.prompt(message, i18n.global.t('profile.confirm'), options))
}

async function accepted(dialog) {
  try {
    await dialog
    return true
  } catch (reason) {
    if (reason === 'cancel' || reason === 'close') return false
    throw reason
  }
}
