const noticeIcons = {market:'◉',auction:'◉',flight:'➤',egg:'◈',growth:'✦',rest:'☾',duel:'⚔'}
const noticeTime = new Intl.DateTimeFormat('pl-PL',{
  day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'
})

function renderInbox({unread,latest}) {
  $('#unread').hidden = !unread
  $('#unread').textContent = unread>99 ? '99+' : unread
  $('#bell').setAttribute('aria-label','Powiadomienia · nieprzeczytane: '+unread)
  $('#inboxCount').textContent = unread ? 'Nowe: '+unread : 'Brak nowych powiadomień'
  $('#readAll').hidden = !unread
  const list = $('#notices')
  const focused = list.contains(document.activeElement) && document.activeElement.dataset.notice
  list.replaceChildren(...latest.map(item=>{
    const row = document.createElement('button')
    row.dataset.notice = item.id
    row.className = 'notice fresh'
    row.innerHTML = '<span aria-hidden="true"></span><b></b><time></time><span></span>'
    row.firstChild.textContent = noticeIcons[item.kind]
    row.querySelector('b').textContent = item.title
    const stamp = row.querySelector('time')
    stamp.dateTime = item.occurred
    stamp.textContent = noticeTime.format(new Date(item.occurred))
    stamp.title = new Date(item.occurred).toLocaleString('pl-PL')
    row.lastChild.textContent = item.detail
    row.setAttribute('aria-label','Nowe · '+item.title+' · '+item.detail+' · '+stamp.textContent)
    row.onclick = async () => {
      if (busy) return
      await sync({action:'seen',id:item.id})
      $('#inbox').hidePopover()
      const d = state.dragons.find(x=>x.id===item.dragon_id)
      if (item.report_id) { location.hash='raporty/'+item.report_id; showReports() }
      else if (item.kind==='market') { location.hash='bazar'; marketTab(false) }
      else if (item.kind==='auction') { location.hash='bazar/smoki'; marketTab(true) }
      else if (item.kind==='duel') {
        openArena(d?.id)
        arenaTab(true)
      } else if (d) selectDragon(d)
      else notify('Ten smok został uwolniony.')
    }
    return row
  }))
  if (!latest.length) {
    const empty = document.createElement('p')
    empty.textContent = 'Tutaj zobaczysz powroty z wypraw, rozwój smoków i wyniki walk.'
    list.append(empty)
  }
  if (focused) list.querySelector('[data-notice="'+focused+'"]')?.focus({preventScroll:true})
}
$('#readAll').onclick = () => sync({action:'seen',id:'all'})
$('#inbox').addEventListener('toggle',event=>{
  if (event.newState==='open') {
    $('#notices').scrollTop=0
    if (!socket || socket.readyState!==WebSocket.OPEN) sync()
  }
})
