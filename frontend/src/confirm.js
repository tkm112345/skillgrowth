import { ElMessageBox } from 'element-plus'

// ElMessageBox.confirm and .prompt reject with 'cancel' / 'close' when the
// user backs out; awaiting them bare turned every cancel into an unhandled
// rejection. Resolves true when confirmed, false when cancelled or closed.
async function confirmed(dialog) {
  try {
    await dialog
    return true
  } catch (action) {
    if (action === 'cancel' || action === 'close') return false
    throw action
  }
}

export function confirmAction(message, title, options) {
  return confirmed(ElMessageBox.confirm(message, title, options))
}

// Same, for a dialog where the user has to type something to confirm
// (checked by options.inputPattern).
export function confirmByTyping(message, title, options) {
  return confirmed(ElMessageBox.prompt(message, title, options))
}
