// A selection navigates to a separately authenticated origin. No credentials travel with it.
import {installChat} from './chat.js'
const panels = [...document.querySelectorAll('[data-printer-settings]')]
const switcher = document.querySelector('#printerSwitch')
const node = (tag, text) => {
  const item = document.createElement(tag)
  item.textContent = text
  return item
}

function input(panel, caption, type, value) {
  const field = document.createElement('input')
  field.type = type
  if (type === 'checkbox') field.checked = value
  else { field.value = value; field.maxLength = 32 }
  const label = node('label', caption)
  label.append(field)
  panel.append(label)
  return field
}

function selector(data) {
  switcher.replaceChildren()
  for (const item of data.printers) {
    const suffix = item.enabled ? '' : ' · Setup'
    const option = node('option', item.label + ' · ' + item.id.slice(-6) + suffix)
    option.value = item.id
    option.selected = item.id === data.current
    switcher.append(option)
  }
  switcher.hidden = data.printers.length < 2
  switcher.onchange = () => {
    const target = data.printers.find(p => p.id === switcher.value)
    switcher.value = data.current
    if (target?.origin.startsWith('https://')) location.assign(target.origin)
  }
}

function controls(panel, printer, api, draw) {
  const name = input(panel, 'Printer name', 'text', printer.label)
  const enabled = input(panel, 'Enable this printer', 'checkbox', printer.enabled)
  const test = node('button', 'Test printer and camera')
  const image = document.createElement('img')
  image.alt = 'Current camera view for ' + printer.label
  image.hidden = true
  image.width = 280
  const message = node('p', 'Check the hostname and camera before enabling this printer.')
  message.setAttribute('role','status')
  panel.append(test, image, message)
  const confirm = input(panel, 'I verified the printer and camera in person', 'checkbox', false)
  confirm.disabled = true
  const save = node('button', printer.version ? 'Save printer' : 'Add printer')
  test.type = save.type = 'button'
  save.disabled = true
  panel.append(save)
  confirm.onchange = () => { save.disabled = !confirm.checked }
  test.onclick = async () => {
    confirm.checked = false
    test.disabled = confirm.disabled = save.disabled = image.hidden = true
    message.textContent = 'Checking the configured printer…'
    try {
      const result = await api('setup/check', {action:'camera',expected:printer.hostname})
      image.src = 'data:image/jpeg;base64,' + result.frame
      image.hidden = confirm.disabled = false
      message.textContent = 'Hostname matches. Verify the camera view.'
    } catch (error) { message.textContent = error.message }
    finally { test.disabled = false }
  }
  save.onclick = async () => {
    save.disabled = true
    try {
      const result = await api('fleet',{id:printer.id,version:printer.version,label:name.value,enabled:enabled.checked,confirmed:confirm.checked})
      draw(result,'Saved. ' + (enabled.checked ? 'Printer enabled.' : 'Printer disabled.'))
    } catch (error) { message.textContent = error.message; save.disabled = false }
  }
}

export async function installFleet(api) {
  function draw(data, message = '') {
    selector(data)
    const current = data.printers.find(p => p.id === data.current)
    installChat(api,current,data.managed)
    for (const panel of panels) {
      panel.replaceChildren(node('h3','Printer · ' + current.label),node('p','Printer ID ' + current.id))
      if (message) panel.append(node('p',message))
      if (data.managed) {
        panel.append(node('p',current.hostname + ' · ' + (current.enabled ? 'Enabled' : 'Setup required')))
        controls(panel,current,api,draw)
      } else panel.append(node('p','Single-printer installation. This ID stays with the printer’s jobs and history.'))
    }
  }
  try {
    const data = await api('fleet')
    draw(data)
    return data
  }
  catch { for (const panel of panels) panel.textContent = 'Printer inventory unavailable. Check service health.' }
}
