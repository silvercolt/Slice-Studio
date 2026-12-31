import {configureCore} from './core-guide.js'
import {installCalibration} from './calibration.js'
const dialog = document.querySelector('#setupGuide')
const find = selector => dialog.querySelector(selector)
const steps = [...dialog.querySelectorAll('[data-guide]')]
const commands = [...dialog.querySelectorAll('pre')].map(block => [block, block.textContent])
let position = 0
let core

function manualScreens() {
  const target = find('[name=target]:checked').value
  const images = find('[name=images]:checked').value
  const paths = new Set([target, images])
  if (target !== 'demo') paths.add('printer')
  for (const item of dialog.querySelectorAll('[data-path]')) {
    item.hidden = !paths.has(item.dataset.path)
  }
  const route = steps.filter(step => !step.dataset.path || paths.has(step.dataset.path))
  for (const [block, original] of commands) {
    block.textContent = images === 'hub' ? original.replaceAll('bash studio ', 'bash studio hub ') : original
  }
  return route
}

function render() {
  const route = core ? core.screens : manualScreens()
  const active = route[position]
  for (const step of core ? route : steps) step.hidden = step !== active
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

function restore(data, step = data.step) {
  saved = data
  position = data.state === 'finished' ? 0 : step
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
  if (!saved) return
  render()
  focusStep()
}

function focusStep() {
  find('#guideHeading').focus()
  dialog.scrollTop = 0
  core?.activate(position)
}

function controls(busy) {
  pending = busy
  next.disabled = busy
  find('#guideBack').disabled = busy || position === 0
  find('#guideReset').disabled = busy
  document.querySelector('#skipGuide').disabled = busy
  for (const group of dialog.querySelectorAll('fieldset')) group.disabled = busy
}

export function installGuide(api, download, inventory) {
  const discard = installCalibration(api, download)
  dialog.addEventListener('close', () => {
    discard()
    core?.close()
    if (core && position === 2) position = 1
  })
  async function load() {
    controls(true)
    for (const step of steps) step.hidden = true
    try {
      const data = await inventory
      if (!data) throw Error('Inventory unavailable')
      const progress = await api('setup')
      if (data.core) {
        core = configureCore(data, api, step => {
          position = step
          openWizard()
        })
        const printer = data.printers.find(row => row.id === data.current)
        const resume = progress.state === 'active' && progress.step >= 3 && printer.enabled
        restore(progress, resume ? 1 : 0)
        if (progress.state === 'new' && !location.search) openWizard()
      } else restore(progress)
    } catch {
      message.textContent = 'Check System health and reload to retry.'
      find('#guideHeading').textContent = 'Setup unavailable'
      for (const step of steps) step.hidden = true
      for (const id of ['guideProgress','guideReset','guideNext','guideBack']) find('#'+id).hidden = true
    } finally {
      controls(false)
    }
  }

  // Keep legacy route indices so a previous compatible release can still resume.
  function update(step, state) {
    if (core) {
      const target = saved.target === 'vision' ? 'vision' : 'lan'
      const index = [2,4,target === 'vision' ? 6 : 5][step]
      return {target,images:saved.images,step:index,state,revision:saved.revision}
    }
    return {
      target: find('[name=target]:checked').value,
      images: find('[name=images]:checked').value,
      step, state, revision: saved?.revision
    }
  }

  async function move(step, state = 'active') {
    if (pending) return
    controls(true)
    try {
      if (core && state !== 'skipped' && (step > position || state === 'finished')) {
        const problem = await core.validate(position)
        if (problem) {
          message.textContent = problem
          return
        }
      }
      restore(await api('setup', update(step,state)), step)
      message.textContent = 'Saved on this installation'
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

  document.querySelector('#settingsGuide').onclick = openWizard
  document.querySelector('#openGuide').onclick = openWizard
  document.querySelector('#resumeGuide').onclick = openWizard
  document.querySelector('#skipGuide').onclick = () => move(position, 'skipped')
  dialog.onchange = event => { if (!core && event.target.type === 'radio') render() }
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
