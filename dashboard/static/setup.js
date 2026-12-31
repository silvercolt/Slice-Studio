import {installCalibration} from './calibration.js'
const dialog = document.querySelector('#setupGuide')
const find = selector => dialog.querySelector(selector)
const steps = [...dialog.querySelectorAll('[data-guide]')]
const commands = [...dialog.querySelectorAll('pre')].map(block => [block, block.textContent])
let position = 0


// Reuse the registration, hardware, and component controls from Settings.
// Keep the persisted wizard indices unchanged across the two installation paths.
const panel = document.getElementById('componentPanel')
const home = panel.parentElement
const afterPanel = panel.nextSibling
let core = false
let verifyReady

function paragraph(text) {
  const copy = document.createElement('p')
  copy.textContent = text
  return copy
}

function configureCore(data, api) {
  core = true
  dialog.classList.add('managedCore')
  const printer = data.printers.find(item => item.id === data.current)
  const [choice, identity, , registration, hardware, calibration, options, review] = steps
  choice.dataset.guide = 'Set up this printer'
  choice.querySelector('p').textContent = 'Studio Core is running. Choose monitoring options for this printer. You can return through Settings.'
  choice.querySelector('[value=demo]').closest('label').hidden = true
  choice.querySelector('fieldset:last-of-type').hidden = true
  choice.lastElementChild.hidden = true
  identity.dataset.guide = 'Confirm the intended printer'
  identity.replaceChildren(paragraph(printer.label + ' · ' + printer.hostname), paragraph('Match this name to the physical printer. If it is different, close setup and select the correct printer first.'))
  registration.dataset.guide = 'Register and enable'
  registration.replaceChildren(paragraph('Test the connection. Verify the image in person, enable this printer and save it.'), find('[data-printer-settings]'))
  hardware.dataset.guide = 'Match the installed hardware'
  hardware.replaceChildren(paragraph('Match the nozzle, filament and plate to the machine. Save changes before slicing.'), find('[data-hardware]'))
  find('#expectedPrinter').defaultValue = printer.hostname
  calibration.querySelector('#frameReview p').textContent = 'Check the registered printer. Capture both views from its live camera only.'
  options.dataset.guide = 'Add optional monitoring'
  options.replaceChildren(paragraph('Install Detect Agent first. Local AI review is optional. Wait for installation to complete or return later through Settings.'))
  review.dataset.guide = 'Check readiness'
  const result = paragraph('')
  result.id = 'coreResult'
  result.setAttribute('role','status')
  review.replaceChildren(result, find('#fleetGuide'), paragraph('Confirm the correct live camera, plate and filament in Monitor. Finishing setup does not approve a print.'))
  verifyReady = async () => {
    result.textContent = 'Checking registration, hardware and services…'
    const ready = await readiness(api)
    result.textContent = ready || 'Registration, hardware and services are ready.'
    return !ready
  }
}

async function readiness(api) {
  try {
    const [fleet, health, hardware] = await Promise.all([api('fleet'), api('health'), api('hardware')])
    const printer = fleet.printers.find(p => p.id === fleet.current)
    if (!printer?.enabled) return 'Go back to Register and enable. Verify and save this printer.'
    if (!hardware.options.some(p => p.profile === hardware.profile && p.digest === hardware.digest)) {
      return 'Review the installed hardware and save a compatible profile.'
    }
    if (health.ready !== true) return 'Not ready yet. Check System health in Settings and verify initial calibration. Choose Finish to check again.'
    if (find('[value=vision]').checked && health.detector === 'Disabled') return 'Detect Agent is disabled. Go back to install it or choose the printer-only path.'
    return ''
  } catch {
    return 'Readiness unavailable. Check the connection and choose Finish to retry.'
  }
}

function activateCore() {
  const active = steps.find(step => !step.hidden)
  if (active === steps[6]) {
    active.append(panel)
    document.getElementById('refreshComponents').click()
  }
  if (active === steps[5]) {
    const name = find('#expectedPrinter')
    if (!name.value) name.value = name.defaultValue
  }
  if (active === steps[7]) void verifyReady()
}

function printerPath() {
  if (core && find('[value=demo]').checked) find('[value=lan]').checked = true
}

function render() {
  printerPath()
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
  if (core) activateCore()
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
    if (dialog.contains(panel)) home.insertBefore(panel, afterPanel)
  })
  async function load() {
    controls(true)
    try {
      const data = await inventory
      if (data?.core) configureCore(data, api)
      restore(await api('setup'))
    } catch {
      message.textContent = 'Progress unavailable. Reload the page to retry. You can still review the guide.'
    } finally {
      controls(false)
    }
  }

  async function move(step, state = 'active') {
    if (pending) return
    printerPath()
    const choice = {
      target: find('[name=target]:checked').value,
      images: find('[name=images]:checked').value,
      step, state, revision: saved?.revision
    }
    controls(true)
    try {
      if (core && state === 'finished' && !await verifyReady()) return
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

  document.querySelector('#settingsGuide').onclick = openWizard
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
