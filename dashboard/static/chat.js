// Pairing codes are one-time public challenges. Credentials stay in the client process.
const byId = id => document.getElementById(id)

function clientRow(item, update) {
  const row = document.createElement('p')
  const scope = item.scope === 'prepare' ? 'Read and prepare' : 'Read only'
  const state = item.paired ? 'Connected' : 'Awaiting client'
  row.textContent = [item.client, scope, state, 'Expires ' + new Date(item.expires * 1000).toLocaleString()].join(' · ') + ' '
  const revoke = document.createElement('button')
  revoke.type = 'button'
  revoke.className = 'outline'
  revoke.textContent = item.paired ? 'Revoke' : 'Cancel pairing'
  revoke.setAttribute('aria-label',revoke.textContent + ' for ' + item.client)
  revoke.onclick = () => update({revoke:item.grant})
  row.append(revoke)
  return row
}

export function installChat(api, printer, managed) {
  const panel = byId('chatPanel')
  panel.hidden = !managed || location.protocol !== 'https:'
  if (panel.hidden) return
  const message = byId('chatMessage')
  const clients = byId('chatClients')
  const controls = byId('chatControls')
  const code = byId('chatCode')
  const client = byId('chatClient')
  const prepare = byId('chatPrepare')
  byId('chatTarget').textContent = printer.label + ' · ' + printer.id.slice(-6)
  controls.disabled = !printer.enabled
  clients.replaceChildren()
  message.textContent = printer.enabled ? 'Choose Refresh access to see or revoke clients.' : 'Enable this printer before pairing.'
  async function update(data) {
    controls.disabled = true
    try {
      const result = await api('chat/access', data)
      clients.replaceChildren(...result.clients.map(item => clientRow(item,update)))
      message.textContent = result.clients.length ? 'Access updated. Refresh after pairing.' : 'No clients have access.'
    } catch (error) {
      message.textContent = error.message
    } finally {
      controls.disabled = false
    }
  }
  byId('chatRefresh').onclick = () => update({})
  byId('chatPair').onclick = async () => {
    const grant = {
      client:client.value.trim(), code:code.value.trim(), printer:printer.id,
      scope:prepare.checked ? 'prepare' : 'read'
    }
    code.value = ''
    prepare.checked = false
    await update(grant)
  }
}
