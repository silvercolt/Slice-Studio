import {binding,checkCore,currentPrinter,drawChecks,materials} from './core-checks.js'
import {installFleet} from './fleet.js'

const el = id => document.getElementById(id)
const dialog = el('setupGuide')
const panel = el('componentPanel')
const home = panel.parentElement
const afterPanel = panel.nextSibling
const unavailable = 'Checks unavailable. Check your connection and retry.'
const changed = 'Configuration changed. Reload and verify this printer again.'

function composeScreens(printer) {
  const controls = el('guideNext').parentElement
  controls.before(el('preparedSteps').content.cloneNode(true))
  el('corePresets').append(dialog.querySelector('[data-hardware]'))
  el('coreFrames').append(el('frameReview'),el('manualCheck'))
  el('coreReview').append(el('fleetGuide'))
  for (const step of dialog.querySelectorAll('div[data-guide]')) step.remove()
  dialog.classList.add('managedCore')
  el('expectedPrinter').readOnly = true
  el('expectedPrinter').defaultValue = printer.hostname
  dialog.querySelector('#frameReview p').textContent = 'Use the verified live camera only. Never move the printer from this guide.'
  el('setupPrompt').querySelector('small').textContent = 'Continue on this printer. Recheck physical details after an interruption.'
  return [el('corePrinter'),el('coreHardware'),el('coreReview')]
}

function destinations(data) {
  const choices = el('coreDestination')
  el('coreChoice').hidden = data.printers.length < 2
  for (const p of data.printers) choices.add(new Option(p.label+' · '+p.id.slice(-6),p.id,false,p.id===data.current))
  choices.onchange = () => {
    const target = data.printers.find(p => p.id === choices.value)
    choices.value = data.current
    if (target?.origin.startsWith('https://')) globalThis.location.assign(target.origin)
  }
}

function showModuleSettings(section) {
  dialog.close()
  el('openSettings').click()
  requestAnimationFrame(() => {
    const target = section.querySelector('[tabindex="-1"]') || section
    target.tabIndex = -1
    target.focus()
    target.scrollIntoView({block:'start'})
  })
}

function settingsChecks(api,repair) {
  el('coreStatus').hidden = false
  const diagnostics = document.createElement('details')
  const summary = document.createElement('summary')
  summary.textContent = 'Advanced service diagnostics'
  el('systemHealth').append(diagnostics)
  diagnostics.append(summary,el('serviceList'))
  const output = el('coreSettings')
  let request = 0
  async function check(health) {
    const seq = ++request
    try {
      const report = await checkCore(api,health)
      if (seq !== request) return
      drawChecks(output,report)
      output.prepend(report.ready ? 'Ready' : 'Check setup')
      const action = report.blocked?.action
      const step = {printer:0,materials:1}[action] ?? 2
      el('coreRepair').textContent = ['Confirm printer','Check materials and camera','Check readiness'][step]
      el('coreRepair').onclick = () => repair(step)
    } catch {
      if (seq === request) output.textContent = unavailable
    }
  }
  el('coreRepair').onclick = () => repair(0)
  el('systemHealth').addEventListener('healthchecked',event => {
    if (!el('viewSettings').hidden) void check(event.detail)
  })
  return check
}

function summarizeSpools(slots) {
  el('coreSpools').replaceChildren(...slots.map(item => {
    const entry = document.createElement('li')
    entry.textContent = 'Slot '+item.slot+' · '+item.brand+' '+item.product
    return entry
  }))
}

function displayCalibration(connector) {
  const needed = connector === 'Waiting for calibration'
  el('frameReview').hidden = !needed
  if (needed) {
    el('coreCalibration').textContent = 'First calibration required. Clear the bed and capture the two live views.'
    el('expectedPrinter').value = el('expectedPrinter').defaultValue
    el('verifyPrinter').click()
  } else {
    el('coreCalibration').textContent = connector === 'Running'
      ? 'Existing references verified by the connector. No replacement needed.'
      : 'Reference status unavailable. Ask an administrator to check the connector.'
  }
}

function selectedHardware(model) {
  const select = el('corePresets').querySelector('select')
  return select?.value === model.profile && select.dataset.digest === model.digest &&
    select.dataset.revision === String(model.revision)
}

function eligibility(report,approval,box) {
  if (binding(report.printer) !== approval.binding || !report.printer.enabled) return changed
  if (!selectedHardware(report.hardware)) return 'Save the selected hardware or reload to check the current settings.'
  if (materials({...report,slots:box.slots}) !== approval.materials) return changed
  if (report.health.connector !== 'Running') return 'Check calibration and wait for the connector before continuing.'
  return ''
}

async function finalCheck(api,report) {
  if (!report.ready) return 'Check the required services or use Fix in Settings.'
  const frame = await api('setup/check',{action:'camera',expected:report.printer.hostname})
  return frame.proof && frame.frame ? '' : 'Camera unavailable. Retry the printer check.'
}

async function preview(api,printer) {
  const result = await api('setup/check',{action:'camera',expected:printer.hostname})
  if (!result.frame || !result.proof) throw Error('No verified frame')
  const image = el('coreView')
  image.src = 'data:image/jpeg;base64,'+result.frame
  await image.decode()
}

function registration(api,approval) {
  let capture = 0
  const match = el('coreMatch')
  const test = el('coreTest')
  const image = el('coreView')
  const status = el('coreCameraStatus')

  function clear() {
    capture++
    match.checked = false
    match.disabled = image.hidden = true
    image.removeAttribute('src')
  }

  async function show() {
    clear()
    const seq = capture
    status.textContent = 'Checking the approved camera and printer…'
    el('coreConnector').textContent = ''
    test.disabled = true
    try {
      const report = await checkCore(api)
      if (seq !== capture) return
      const printer = report.printer
      el('coreIdentity').textContent = printer.label+' · '+printer.hostname
      el('coreConnector').textContent = 'Connector · '+report.health.connector
      approval.binding = binding(printer)
      await preview(api,printer)
      if (seq !== capture) return
      match.disabled = image.hidden = false
      status.textContent = 'Verify the live view before continuing.'
    } catch {
      if (seq === capture) status.textContent = 'Camera or printer unavailable. Retry with Refresh camera. If the name differs, ask an administrator.'
    } finally {
      if (seq === capture) test.disabled = false
    }
  }

  async function enable() {
    if (!match.checked || match.disabled) return 'Confirm the printer and its live camera first.'
    const current = currentPrinter(await api('fleet'))
    if (binding(current) !== approval.binding) return changed
    if (current.enabled) return ''
    const saved = await api('fleet',{id:current.id,label:current.label,enabled:true,confirmed:true,version:current.version})
    approval.binding = binding(currentPrinter(saved))
    await installFleet(api)
    return ''
  }

  test.onclick = show
  return {show,clear,enable}
}

export function configureCore(data, api, repair) {
  const printer = currentPrinter(data)
  const screens = composeScreens(printer)
  const approval = {binding:binding(printer)}
  const registrationCheck = registration(api,approval)
  const refreshSettings = settingsChecks(api,repair)
  destinations(data)
  const confirm = el('coreMaterials')
  const message = el('guideMessage')
  let view = 0

  async function inspect() {
    const seq = ++view
    const result = el('coreResult')
    result.textContent = 'Checking services…'
    el('coreChecks').replaceChildren()
    try {
      const report = await checkCore(api)
      if (seq !== view) return
      drawChecks(el('coreChecks'),report)
      result.textContent = report.ready ? 'Printer services ready.' : 'Check the required services before finishing.'
      return report
    } catch {
      if (seq === view) result.textContent = unavailable
    }
  }

  function review() {
    el('coreModules').append(panel)
    el('refreshComponents').click()
    const chat = el('chatPanel')
    el('coreChat').hidden = !chat || chat.hidden
    el('coreChat').onclick = () => showModuleSettings(chat)
    el('coreScope').textContent = el('coreChat').hidden ? '' :
      'Chat access is optional. Start with read-only access. Review permissions before sharing printer status.'
    void inspect()
  }

  async function matchMaterials() {
    const seq = ++view
    confirm.checked = false
    confirm.disabled = true
    el('frameReview').hidden = true
    el('coreCalibration').textContent = 'Checking spools and references…'
    el('coreSpools').replaceChildren()
    try {
      const [report,box] = await Promise.all([checkCore(api),api('box')])
      if (seq !== view) return
      if (binding(report.printer) !== approval.binding) {
        message.textContent = changed
        return
      }
      summarizeSpools(box.slots)
      displayCalibration(report.health.connector)
      approval.materials = materials({...report,slots:box.slots})
      confirm.disabled = false
    } catch {
      if (seq === view) el('coreCalibration').textContent = unavailable
    }
  }

  function activate(step) {
    if (step !== 0) registrationCheck.clear()
    if (step === 0) void registrationCheck.show()
    if (step === 1) void matchMaterials()
    if (step === 2) review()
  }

  async function validate(step) {
    try {
      if (step === 0) return await registrationCheck.enable()
      if (!confirm.checked || confirm.disabled) return 'Check the installed hardware and confirm the spools first.'
      const [report,box] = await Promise.all([step === 2 ? inspect() : checkCore(api),api('box')])
      if (!report) return unavailable
      const blocked = eligibility(report,approval,box)
      if (blocked) return blocked
      if (step === 2) return await finalCheck(api,report)
      return ''
    } catch {
      return unavailable
    }
  }

  function close() {
    view++
    registrationCheck.clear()
    confirm.checked = false
    if (dialog.contains(panel)) home.insertBefore(panel,afterPanel)
    if (!el('viewSettings').hidden) void refreshSettings()
  }

  el('coreRetry').onclick = () => { void inspect() }
  el('coreFix').onclick = () => showModuleSettings(el('systemHealth'))
  el('corePresets').onchange = () => { confirm.checked = false }
  el('coreReload').onclick = () => { void matchMaterials() }
  document.addEventListener('hardwarechanged',() => {
    if (dialog.open && !el('coreHardware').hidden) void matchMaterials()
    if (!el('viewSettings').hidden) void refreshSettings()
  })
  void refreshSettings()
  return {screens,activate,validate,close}
}
