// Operator reviews both views before local export or authenticated first installation.
const el = id => document.getElementById(id)
const keys = ['empty', 'alternate']
const pixels = 640 * 480

function inspect(canvas, bitmap) {
  if (bitmap.width !== 640 || bitmap.height !== 480) throw Error('Use a 640 × 480 camera JPEG.')
  const ctx = canvas.getContext('2d')
  ctx.drawImage(bitmap, 0, 0)
  const rgba = ctx.getImageData(0, 0, 640, 480).data
  let sum = 0
  let squares = 0
  for (let i = 0; i < rgba.length; i += 4) {
    const level = (299 * rgba[i] + 587 * rgba[i+1] + 114 * rgba[i+2]) / 1000
    sum += level
    squares += level * level
  }
  if (squares / pixels - (sum / pixels) ** 2 < 22 ** 2) throw Error('Low contrast. Check lighting and retake the frame.')
  return ctx.getImageData(360, 0, 216, 80).data
}

function changed(a, b) {
  let total = 0
  for (let i = 0; i < a.length; i += 4) {
    total += Math.abs(a[i] - b[i]) + Math.abs(a[i+1] - b[i+1]) + Math.abs(a[i+2] - b[i+2])
  }
  return total / (216 * 80 * 3) >= 3
}

async function decode(raw) {
  if (raw.length < 1000 || raw.length > 4194304 || raw[0] !== 255 || raw[1] !== 216) {
    throw Error('Select a camera JPEG up to 4 MiB.')
  }
  return createImageBitmap(new Blob([raw], {type:'image/jpeg'}))
}

function encode(raw) {
  const parts = []
  for (let i = 0; i < raw.length; i += 16384) parts.push(String.fromCodePoint(...raw.subarray(i, i+16384)))
  return btoa(parts.join(''))
}

export function installCalibration(api, download) {
  const name = el('expectedPrinter')
  const confirm = el('emptyVerified')
  const message = el('frameMessage')
  const match = el('printerMatch')
  const save = el('downloadPair')
  const install = el('installPair')
  const frames = new Map()
  let generation = 0
  let verified = false

  function managed(enabled) {
    el('directPair').hidden = !enabled
    for (const id of ['manualPair', 'manualCheck', 'downloadPair']) el(id).hidden = enabled
    for (const key of keys) el(key+'File').disabled = enabled
  }

  function clear(key) {
    frames.delete(key)
    el(key+'Preview').getContext('2d').clearRect(0, 0, 640, 480)
    confirm.checked = false
    confirm.disabled = true
    save.disabled = true
    install.disabled = true
  }

  function reset() {
    generation++
    verified = false
    match.textContent = ''
    message.textContent = 'No frames selected.'
    for (const key of keys) {
      clear(key)
      el(key+'File').value = ''
      el(key+'Capture').disabled = true
    }
  }

  function report() {
    if (frames.size < 2) return 'Frame checked. Add the other view.'
    if (!changed(frames.get('empty').area, frames.get('alternate').area)) {
      return 'The chain region looks unchanged. Retake the alternate view.'
    }
    confirm.disabled = false
    return 'Two views checked. Verify the printer and both images before continuing.'
  }

  async function review(key, file) {
    const token = ++generation
    clear(key)
    message.textContent = 'Checking frame…'
    try {
      const {raw, proof} = file ? {raw:await localFrame(file)} : await cameraFrame()
      const bitmap = await decode(raw)
      try {
        if (token !== generation) return
        frames.set(key, {area:inspect(el(key+'Preview'), bitmap), raw, proof})
        message.textContent = report()
      } finally {
        bitmap.close()
      }
    } catch (error) {
      if (token !== generation) return
      clear(key)
      message.textContent = error.message
    }
  }

  async function localFrame(file) {
    if (file.size > 4194304) throw Error('Choose a file up to 4 MiB.')
    return new Uint8Array(await file.arrayBuffer())
  }

  async function cameraFrame() {
    if (!verified) throw Error('Check the printer first.')
    const result = await api('setup/check', {action:'camera', expected:name.value})
    return {raw:Uint8Array.from(atob(result.frame), char => char.codePointAt(0)), proof:result.proof}
  }

  el('verifyPrinter').onclick = async () => {
    reset()
    const token = generation
    match.textContent = 'Checking printer…'
    try {
      const result = await api('setup/check', {action:'printer', expected:name.value})
      if (generation !== token) return
      managed(result.managed === true)
      verified = true
      match.textContent = 'Hostname matched. Capture a frame to check the camera.'
      for (const key of keys) el(key+'Capture').disabled = false
    } catch (error) {
      if (generation === token) match.textContent = error.message
    }
  }
  name.oninput = reset
  for (const key of keys) {
    el(key+'Capture').onclick = () => review(key)
    el(key+'File').onchange = event => {
      const file = event.target.files[0]
      if (file) return review(key, file)
    }
  }
  confirm.onchange = () => {
    save.disabled = !confirm.checked
    install.disabled = !confirm.checked || !verified || !keys.every(key => frames.get(key)?.proof)
  }

  function receipt(key) {
    const {raw, proof} = frames.get(key)
    return {frame:encode(raw), proof}
  }

  install.onclick = async () => {
    if (confirm.disabled || !confirm.checked || install.disabled || !verified) return
    const token = generation
    install.disabled = true
    confirm.checked = false
    confirm.disabled = true
    message.textContent = 'Confirming printer identity, idle state and both images…'
    try {
      const result = await api('setup/calibrate', {
        confirmed:true, expected:name.value.trim(), empty:receipt('empty'), alternate:receipt('alternate')
      })
      if (generation !== token) return
      if (!result.installed) throw Error('Check the connector before retrying.')
      reset()
      message.textContent = 'First references installed. Verify connector readiness in Settings.'
    } catch (error) {
      if (generation !== token) return
      reset()
      message.textContent = error.message
    }
  }
  save.onclick = () => {
    if (confirm.disabled || !confirm.checked) return
    const pair = {confirmed:true, empty:encode(frames.get('empty').raw), alternate:encode(frames.get('alternate').raw)}
    download(new Blob([JSON.stringify(pair)], {type:'application/json'}), 'slice-calibration.json')
    message.textContent = 'Pair exported. No active references changed.'
  }
  return () => {
    name.value = ''
    reset()
  }
}
