const byId = id => document.getElementById(id)
const hints = {
  Dashboard: 'The authenticated API responded.',
  Preferences: 'Reload settings. Check storage access and database compatibility if unavailable.',
  Printer: 'Telemetry must be online and less than 45 seconds old. Check Moonraker.',
  Connector: 'Check the qidi-mcp container. Running does not verify transfer or approval.',
  Slicer: 'Check the local QIDI image or native installation. No slice was run.',
  Profile: 'Prepare the machine profile and verify it against the physical printer.',
  Camera: 'Open Monitor → Live to check a recent frame and inspect the plate.',
  Advisor: 'Reviews run on demand. Check the engine and model if a review stalls.',
  Detector: 'Idle means no active inference. During printing, check the camera and worker logs if scans stop.'
}
const observed = new Set(['Responding', 'Loaded', 'Online', 'Running', 'Installed', 'Present', 'Recent frame', 'Reporting', 'Idle'])

function renderHealth(rows, demo, evidence) {
  const list = byId('serviceList')
  list.replaceChildren()
  let partial = false
  let problem = false
  for (const [name, value] of Object.entries(rows)) {
    const status = value || 'Unknown'
    const ok = observed.has(status)
    const disabled = status === 'Disabled'
    if (status === 'Unverified' || status === 'Native · unverified') partial = true
    else if (!ok && !disabled) problem = true
    const entry = document.createElement('div')
    const badge = document.createElement('strong')
    badge.textContent = status
    badge.dataset.state = ok ? 'good' : 'check'
    if (disabled) badge.dataset.state = 'off'
    const note = document.createElement('small')
    const age = evidence?.[name.toLowerCase()]?.age
    note.textContent = (Number.isFinite(age) ? 'Last report '+age+'s ago. ' : '') + hints[name]
    entry.append(name, badge, note)
    list.append(entry)
  }
  const trigger = byId('healthButton')
  trigger.dataset.state = partial || problem ? 'check' : 'good'
  let label = demo ? 'Demo' : 'Healthy'
  if (partial) label = 'Partial'
  if (problem) label = 'Check'
  byId('healthLabel').textContent = label
}

function installHardware(api, changed) {
  const panels = [...document.querySelectorAll('[data-hardware]')].map(node => {
    const title = document.createElement('h3')
    title.textContent = 'Printer hardware'
    const label = document.createElement('label')
    label.textContent = 'Nozzle · filament · build plate'
    const select = document.createElement('select')
    label.append(select)
    const save = document.createElement('button')
    save.type = 'button'
    save.textContent = 'Save hardware'
    save.disabled = true
    const note = document.createElement('p')
    note.setAttribute('role', 'status')
    note.textContent = 'Checking compatible presets…'
    node.append(title, label, save, note)
    save.onclick = () => {
      const selected = model.options[select.selectedIndex]
      return sync({profile:selected.profile, digest:selected.digest, revision:model.revision})
    }
    select.onchange = () => { save.disabled = select.selectedIndex < 0 }
    return {select, save, note}
  })
  let model
  async function sync(payload) {
    for (const panel of panels) panel.save.disabled = true
    try {
      model = await api('hardware',payload)
      if (payload) changed()
      for (const {select,save,note} of panels) {
        select.replaceChildren(...model.options.map(item => new Option(
          item.nozzle+' mm · '+item.diameter+' mm · '+item.plate+' ('+item.profile+')',item.profile)))
        select.dataset.revision = String(model.revision)
        select.dataset.digest = model.digest
        select.selectedIndex = model.options.findIndex(item => item.profile === model.profile && item.digest === model.digest)
        save.disabled = select.selectedIndex < 0
        note.textContent = save.disabled ? 'Saved presets changed. Choose again before slicing.' :
          (payload ? 'Hardware saved. Slice again before staging. ' : '') +
          'Only verified combinations are shown. Match the installed hardware and check the bed before printing.'
      }
      if (payload) document.dispatchEvent(new Event('hardwarechanged'))
    } catch (error) {
      for (const panel of panels) panel.note.textContent = error.message+' Reload before saving.'
    }
  }
  void sync()
}

export function installSettings(api, snapshot, reportError, changed) {
  installHardware(api, changed)
  let current
  let services
  let lastFrame = 0
  let timer
  let storage
  let checking = false
  const message = byId('preferenceResult')
  const save = byId('savePreferences')
  const reload = byId('reloadPreferences')

  function summarize() {
    const rows = {Dashboard: services ? 'Responding' : 'Unknown', Preferences: storage}
    if (services?.mode === 'LAN') {
      Object.assign(rows, {
        Printer: services.printer, Connector: services.connector, Slicer: services.slicer,
        Profile: services.profile, Camera: Date.now() - lastFrame < 45000 ? 'Recent frame' : 'Unverified',
        Detector: services.detector, Advisor: services.advisor || "Disabled"
      })
    }
    renderHealth(rows, services?.mode === 'Demo', services?.evidence)
  }

  async function refreshHealth() {
    if (checking || document.hidden) return
    checking = true
    const button = byId('checkServices')
    button.disabled = true
    try {
      services = await api('health')
    } catch {
      services = null
    } finally {
      checking = false
      button.disabled = false
      byId('checkedAt').textContent = 'Last check · ' + new Date().toLocaleTimeString()
      summarize()
      byId('systemHealth').dispatchEvent(new CustomEvent('healthchecked',{detail:services}))
    }
  }

  function apply(data) {
    current = data
    byId('monitorLabel').textContent = data.label
    byId('printerLabel').value = data.label
    byId('healthButton').title = data.label + ' · System health'
    byId('mauto').checked = data.refresh > 0
    byId('cadence').value = String(data.refresh || 15)
    byId('baseline').textContent = 'At first import · ' + data.baseline
    storage = 'Loaded'
    clearInterval(timer)
    if (data.refresh) timer = setInterval(snapshot, data.refresh * 1000)
  }

  async function sync(payload) {
    reload.disabled = true
    save.disabled = true
    message.textContent = payload ? 'Saving…' : 'Loading…'
    try {
      apply(await api('preferences', payload))
      message.textContent = payload ? 'Preferences saved.' : ''
      save.disabled = false
    } catch (error) {
      message.textContent = error.message + ' Reload to use the stored values.'
      storage = 'Check settings'
      save.disabled = !current
    } finally {
      reload.disabled = false
      summarize()
    }
  }

  save.onclick = () => sync({
    revision: current.revision, label: byId('printerLabel').value,
    refresh: byId('mauto').checked ? Number(byId('cadence').value) : 0
  })
  reload.onclick = () => sync()
  byId('checkServices').onclick = refreshHealth
  function observe() {
    refreshHealth().catch(reportError)
  }
  sync().catch(reportError)
  observe()
  setInterval(observe, 30000)
  document.addEventListener('visibilitychange', observe)
  return {
    refreshHealth,
    frame(ok) {
      lastFrame = ok ? Date.now() : 0
      summarize()
    }
  }
}
