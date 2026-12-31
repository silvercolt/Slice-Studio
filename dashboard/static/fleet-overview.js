// Read-only summaries. Each printer keeps its own camera, history and controls.
function element(tag, text) {
  const node = document.createElement(tag)
  node.textContent = text
  return node
}

function activeJob(printer) {
  if (!printer.job) return element('small', 'Waiting for verified job identity')
  const job = element('div', printer.name)
  const progress = printer.progress
  const detail = Number.isFinite(progress) ? Math.round(progress) + '% · ' : ''
  job.append(element('small', detail + 'Job ' + printer.job))
  if (Number.isFinite(progress)) {
    const bar = document.createElement('progress')
    bar.max = 100
    bar.value = progress
    bar.setAttribute('aria-label', printer.label + ' print progress')
    job.append(bar)
  }
  return job
}

function card(printer, current) {
  const tile = document.createElement('article')
  const selected = printer.id === current
  tile.dataset.current = String(selected)
  const name = element('h3', printer.label)
  if (selected) name.append(element('span', 'Selected'))
  const title = printer.mode === 'unavailable' ? 'No fresh data' : printer.mode
  const status = element('strong', title)
  const warning = printer.alerts || ['offline', 'unavailable', 'error', 'shutdown', 'failed', 'paused'].includes(printer.mode)
  if (warning) status.className = 'needsAttention'
  tile.append(name, status)
  if (['printing', 'paused'].includes(printer.mode)) tile.append(activeJob(printer))
  if (printer.mode !== 'disabled' && printer.mode !== 'unavailable') {
    const alarms = printer.alerts ? ' · Alerts ' + printer.alerts : ''
    tile.append(element('small', 'Detect Agent · ' + printer.detector + alarms))
    tile.append(element('small', 'Checked ' + printer.age + 's ago'))
  }
  return tile
}

function showStatus(message) {
  for (const id of ['fleetHealth', 'fleetGuide']) {
    const hint = document.getElementById(id)
    hint.hidden = !message
    hint.textContent = message
  }
}

function display(printers, current) {
  const panel = document.getElementById('fleetOverview')
  panel.hidden = printers.length < 2
  const grid = document.getElementById('fleetCards')
  grid.replaceChildren(...printers.map(printer => card(printer, current)))
  if (panel.hidden) {
    showStatus('')
    return
  }
  const active = printers.filter(p => p.mode !== 'disabled')
  const reporting = active.filter(p => !['offline', 'unavailable', 'unknown'].includes(p.mode))
  showStatus(reporting.length + ' of ' + active.length + ' enabled printers reporting. Open Monitor to compare jobs. Select each printer to verify its camera and notification settings.')
}

let pending = false
export async function refreshFleet(api) {
  if (pending || location.protocol !== 'https:') return
  pending = true
  try {
    const data = await api('fleet/status')
    display(data.printers, data.current)
  } catch {
    const message = 'Printer overview unavailable. Verify each printer separately.'
    document.getElementById('fleetOverview').hidden = false
    document.getElementById('fleetCards').replaceChildren(element('small', message))
    showStatus(message)
  } finally {
    pending = false
  }
}
