let playerProfileRequest = 0

async function showPlayerProfile(userId, form = null) {
  const panel = document.getElementById('playerProfilePanel')
  const request = ++playerProfileRequest
  if (!/^\d+$/.test(userId || '')) {
    panel.textContent = 'Nie znaleziono profilu gracza.'
    return
  }
  if (!form) panel.textContent = 'Wczytywanie profilu…'
  try {
    const response = await fetch('/players/'+userId+'/?fragment=1', form ? {
      method: 'POST', body: new FormData(form)
    } : {})
    if (response.redirected && new URL(response.url).pathname === '/login/') {
      location.href = response.url
      return
    }
    if (!response.ok && response.status !== 400) throw new Error('profile')
    const html = await response.text()
    if (request !== playerProfileRequest || location.hash !== '#profil/'+userId) return
    panel.innerHTML = html
    if (form && response.ok) notify('Opis profilu zapisany.')
  } catch {
    if (request === playerProfileRequest) {
      if (!form) panel.textContent = 'Nie udało się wczytać profilu. Otwórz go ponownie.'
      else notify('Nie udało się zapisać opisu. Spróbuj ponownie.')
    }
  }
}

document.getElementById('playerProfilePanel').addEventListener('click', event => {
  const button = event.target.closest('[data-dragon-dialog]')
  if (button) document.getElementById(button.dataset.dragonDialog).showModal()
})
document.getElementById('playerProfilePanel').addEventListener('submit', event => {
  if (!event.target.matches('[data-profile-edit]')) return
  event.preventDefault()
  showPlayerProfile(location.hash.split('/')[1], event.target)
})
