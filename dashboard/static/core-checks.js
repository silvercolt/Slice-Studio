// Read-only, per-destination evidence shared by Setup Wizard and Settings.
// A progress hint can never stand in for fresh observations.
const healthy = new Set(['Disabled','Reporting','Idle'])

export function currentPrinter(data) {
  if (!data.core || !data.managed || location.protocol !== 'https:') throw Error('Core unavailable')
  const current = data.printers.find(p => p.id === data.current)
  if (!current || current.unavailable) throw Error('Destination unavailable')
  return current
}

export function binding(printer) {
  return JSON.stringify([printer.id,printer.revision,printer.version])
}

export function materials(report) {
  const {hardware,slots} = report
  return JSON.stringify([hardware.revision,hardware.digest,slots])
}

function check(code, label, state, message, action, required = true) {
  return {code, label, state, message, action, required,
    owner: action === 'admin' ? 'administrator' : 'operator',
    observed: Date.now()}
}

function service(code,label,value,expected,advice,action) {
  if (value === expected) return check(code,label,'ready',expected)
  return check(code,label,'blocked',advice,action)
}

function optional(code,label,state) {
  const current = healthy.has(state)
  const message = current ? state : (state || 'Unknown') + ' · Check monitoring in Settings.'
  const phase = current ? 'ready' : 'stale'
  return check(code,label,state === 'Disabled' ? 'optional' : phase,message,'monitoring',false)
}

function registration(printer) {
  return printer.enabled ? check('registration','Printer','ready','Enabled') :
    check('registration','Printer','blocked','Verify the camera and enable this printer.','printer')
}

function calibration(status) {
  if (status === 'Waiting for calibration') {
    return check('connector','Connector','blocked','Complete initial camera calibration.','materials')
  }
  return service('connector','Connector',status,'Running','Check the approved connector and its binding.','admin')
}

function installedProfile(hardware) {
  const valid = hardware.options.some(p => p.profile === hardware.profile && p.digest === hardware.digest)
  return valid ? check('hardware','Hardware','ready','Compatible presets') :
    check('hardware','Hardware','blocked','Choose a compatible hardware profile and save it.','materials')
}

function requiredChecks(printer,hardware,health) {
  return [
    registration(printer),
    calibration(health.connector),
    installedProfile(hardware),
    service('telemetry','Telemetry',health.printer,'Online','Check the connection and retry.','retry'),
    service('slicer','Slicer',health.slicer,'Installed','Verify the approved slicer image.','admin'),
    service('profile','Machine profile',health.profile,'Present','Provide compatible machine presets.','admin')
  ]
}

export async function checkCore(api, services) {
  const [fleet,hardware,health] = await Promise.all([api('fleet'),api('hardware'),services ?? api('health')])
  if (health.mode !== 'LAN') throw Error('Live checks unavailable')
  const printer = currentPrinter(fleet)
  const required = requiredChecks(printer,hardware,health)
  const extras = [optional('detector','Detect Agent',health.detector),optional('advisor','Local AI review',health.advisor)]
  const blocked = required.find(row => row.state !== 'ready')
  const ready = !blocked && health.ready === true
  return {printer,hardware,health,required,extras,ready,blocked}
}

function item(row) {
  const entry = document.createElement('li')
  entry.dataset.state = row.state
  const handoff = row.owner === 'administrator' ? 'Ask an administrator. ' : ''
  const title = document.createElement('strong')
  title.textContent = row.label
  entry.append(title,' · '+handoff+row.message)
  return entry
}

function section(label,checks) {
  const title = document.createElement('h4')
  title.textContent = label
  const list = document.createElement('ul')
  list.append(...checks.map(item))
  return [title,list]
}

export function drawChecks(container,report) {
  const checked = document.createElement('small')
  checked.textContent = 'Checked '+new Date(report.required[0].observed).toLocaleTimeString()
  container.replaceChildren(...section('Required',report.required), ...section('Optional monitoring',report.extras),checked)
  if (!report.ready && !report.blocked) {
    container.append('Readiness unverified. Check System health and any enabled monitoring before continuing.')
  }
}
