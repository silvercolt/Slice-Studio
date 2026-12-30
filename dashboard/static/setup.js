import {installCalibration} from './calibration.js'
const dialog = document.querySelector('#setupGuide')
const find = selector => dialog.querySelector(selector)
const steps = [...dialog.querySelectorAll('[data-guide]')]
const commands = [...dialog.querySelectorAll('pre')].map(block => [block, block.textContent])
let position = 0

function render() {
  const target = find('[name=target]:checked').value
  const images = find('[name=images]:checked').value
  const paths = new Set([target, images])
  if (target !== 'demo') paths.add('printer')
  for (const item of dialog.querySelectorAll('[data-path]')) {
    item.hidden = !paths.has(item.dataset.path)
  }
  const route = steps.filter(step => !step.dataset.path || paths.has(step.dataset.path))
  const active = route[position]
  for (const step of steps) step.hidden = step !== active
  for (const [block, original] of commands) {
    block.textContent = images === 'hub' ? original.replaceAll('bash studio ', 'bash studio hub ') : original
  }
  find('#guideProgress').max = route.length
  find('#guideProgress').value = position + 1
  find('#guidePosition').textContent = 'Step ' + (position + 1) + ' of ' + route.length
  find('#guideHeading').textContent = active.dataset.guide
  find('#guideBack').disabled = position === 0
  find('#guideNext').textContent = position === route.length - 1 ? 'Finish' : 'Continue'
}

const preferences = document.querySelector('#preferences')
export function closeMenu() {
  preferences.open = false
  preferences.querySelector('summary').focus()
}
preferences.addEventListener('keydown', event => {
  if (event.key === 'Escape' && preferences.open) closeMenu()
})
function dismissOutside(event) {
  if (preferences.open && !preferences.contains(event.target)) preferences.open = false
}
document.addEventListener('pointerdown', dismissOutside)
document.addEventListener('focusin', dismissOutside)
const promptBox = document.querySelector('#setupPrompt')
const message = find('#guideMessage')
const next = find('#guideNext')
let saved
let pending = false

function restore(data) {
  saved = data
  position = data.state === 'finished' ? 0 : data.step
  for (const option of dialog.querySelectorAll('input[type=radio]')) {
    option.checked = option.value === data[option.name]
  }
  promptBox.hidden = !['new','active'].includes(data.state)
  document.querySelector('#resumeGuide').textContent = data.state === 'new' ? 'Start setup' : 'Resume setup'
  render()
}

function openWizard() {
  closeMenu()
  dialog.showModal()
  render()
  focusStep()
}

function focusStep() {
  find('#guideHeading').focus()
  dialog.scrollTop = 0
}

function controls(busy) {
  pending = busy
  next.disabled = busy
  find('#guideBack').disabled = busy || position === 0
  find('#guideReset').disabled = busy
  document.querySelector('#skipGuide').disabled = busy
  for (const group of dialog.querySelectorAll('fieldset')) group.disabled = busy
}

export function installGuide(api, download) {
  const discard = installCalibration(api, download)
  dialog.addEventListener('close', discard)
  async function load() {
    controls(true)
    try {
      restore(await api('setup'))
    } catch {
      message.textContent = 'Progress unavailable. Reload the page to retry. You can still review the guide.'
    } finally {
      controls(false)
    }
  }

  async function move(step, state = 'active') {
    if (pending) return
    const choice = {
      target: find('[name=target]:checked').value,
      images: find('[name=images]:checked').value,
      step, state, revision: saved?.revision
    }
    controls(true)
    try {
      if (saved) {
        restore(await api('setup', choice))
        message.textContent = 'Saved on this installation'
      } else {
        position = step
        render()
      }
      discard()
      if (state === 'finished') dialog.close()
      if (state === 'active') focusStep()
    } catch (error) {
      message.textContent = error.message
      if (!dialog.open) openWizard()
    } finally {
      controls(false)
    }
  }

  document.querySelector('#openGuide').onclick = openWizard
  document.querySelector('#resumeGuide').onclick = openWizard
  document.querySelector('#skipGuide').onclick = () => move(position, 'skipped')
  dialog.onchange = event => { if (event.target.type === 'radio') render() }
  find('#guideClose').onclick = () => dialog.close()
  next.onclick = () => {
    if (position + 1 === find('#guideProgress').max) return move(position, 'finished')
    return move(position + 1)
  }
  find('#guideBack').onclick = () => move(position - 1)
  find('#guideReset').onclick = () => {
    for (const option of dialog.querySelectorAll('input[type=radio]')) option.checked = option.defaultChecked
    return move(0)
  }
  return load()
}
