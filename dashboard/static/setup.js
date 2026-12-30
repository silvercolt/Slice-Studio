const dialog = document.querySelector('#setupGuide')
const find = selector => dialog.querySelector(selector)
const steps = [...dialog.querySelectorAll('[data-guide]')]
const commands = [...dialog.querySelectorAll('pre')].map(block => [block, block.textContent])
let position = 0

function render() {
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

function navigate(index) {
  if (index >= find('#guideProgress').max) {
    dialog.close()
    position = 0
    return
  }
  position = index
  render()
  find('#guideHeading').focus()
  dialog.scrollTop = 0
}

const preferences = document.querySelector('#preferences')
function closeMenu() {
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
document.querySelector('#closeSettings').onclick = () => document.querySelector('#viewSettings').close()
export function openSettings() {
  closeMenu()
  document.querySelector('#viewSettings').showModal()
}
document.querySelector('#openGuide').onclick = () => {
  closeMenu()
  render()
  dialog.showModal()
  navigate(position)
}
dialog.onchange = render
find('#guideClose').onclick = () => dialog.close()
find('#guideNext').onclick = () => navigate(position + 1)
find('#guideBack').onclick = () => navigate(position - 1)
find('#guideReset').onclick = () => {
  for (const option of dialog.querySelectorAll('input')) option.checked = option.defaultChecked
  navigate(0)
}
