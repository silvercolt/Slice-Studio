const labels = {
  available: 'Ready to install',
  unapproved: 'Host approval required',
  external: 'Managed on the host',
  blocked: 'Printer busy or unavailable',
  failed: 'Installation stopped',
  interrupted: 'Download interrupted',
  checking: 'Checking printer',
  downloading: 'Fetching model',
  verifying: 'Checking runtime',
  installed: 'Installed',
  pending: 'Install Detect Agent first',
  unmanaged: 'Compose LAN required'
}

const advice = {
  pending: 'Install Detect Agent and check its status before adding local AI review.',
  checking: 'Checking the printer before starting the installation.',
  downloading: 'Download in progress. You can return to Settings later.',
  verifying: 'Verifying the approved files. Do not start another installation.',
  available: 'Wait until the printer is idle. Installation does not start a print.',
  unapproved: 'Ask the operator to prepare the signed component catalog. See docs/COMPONENTS.md.',
  external: 'Existing operator configuration is preserved. Check System health for current activity.',
  blocked: 'Check telemetry and wait for an idle printer before retrying.',
  failed: 'Check broker logs, storage and network access. Retry after correcting the problem.',
  interrupted: 'Retry to reuse verified data and resume the download where supported.',
  installed: 'Check Monitor → Detection for results during the next supervised job.',
  unmanaged: 'Open the private HTTPS dashboard to manage components.'
}

const element = id => document.getElementById(id)
const names = {vision:'Detect Agent', advisor:'Local AI review'}
const busy = new Set(['checking','downloading','verifying'])
const eligible = new Set(['available','blocked','failed','interrupted'])

function display(key,state) {
  const button = element(key+'Install')
  const status = element(key+'Status')
  status.textContent = labels[state] || 'Unavailable'
  status.dataset.active = String(state === 'installed')
  element(key+'Hint').textContent = advice[state] || ''
  button.hidden = !eligible.has(state)
  button.textContent = state === 'available' ? 'Install' : 'Retry'
}

export function componentPanel(api, confirmAction) {
  let pending = false
  let timer
  const message = element('componentResult')
  async function refresh(component) {
    if (pending) return
    pending = true
    clearTimeout(timer)
    const panel = element('componentPanel')
    const buttons = panel.querySelectorAll('button')
    for (const button of buttons) button.disabled = true
    try {
      const payload = component ? {component,confirm:true} : undefined
      const data = await api('components',payload)
      message.textContent = data.version ? 'Signed catalog · v'+data.version : ''
      display('vision',data.vision)
      display('advisor',data.advisor || 'unmanaged')
      if (busy.has(data.vision) || busy.has(data.advisor)) {
        timer = setTimeout(() => {
          if (!element('viewSettings').hidden || panel.closest('dialog[open]')) return refresh()
        },2500)
      }
    } catch (error) {
      for (const key of Object.keys(names)) display(key,'unknown')
      message.textContent = error.message
    } finally {
      pending = false
      for (const button of buttons) button.disabled = false
    }
  }

  for (const [key,name] of Object.entries(names)) {
    element(key+'Install').onclick = async () => {
      const note = key === 'vision'
        ? 'Download and verify the camera model. Start with alerts only. No print will start.'
        : 'Verify the approved local engine and model for advisory use only.'
      if (await confirmAction('Install '+name+'?',note)) await refresh(key)
    }
  }
  element('refreshComponents').onclick = () => refresh()
  return refresh
}
