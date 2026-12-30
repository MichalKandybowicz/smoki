let fighterId, rivalRequest = 0

function arenaTab(history) {
  $('#matches').hidden = history
  $('#duels').hidden = !history
  $('#matchesTab').setAttribute('aria-pressed',!history)
  $('#historyTab').setAttribute('aria-pressed',history)
  $('#arena').scrollTop = 0
}

$('#matchesTab').onclick = () => arenaTab(false)
$('#historyTab').onclick = () => arenaTab(true)
$('#arenaGate').onclick = () => {
  if (!state) return
  const ready = d=>d.stage && !d.ready && d.next_attack<=time()
  const preferred = state.team.find(d=>d.id===current && ready(d)) || state.team.find(ready)
  openArena(preferred?.id || current)
}
function openArena(id) {
  $('#arena').showModal()
  arenaTab(false)
  arenaInfo(id)
}
$('#refreshRivals').onclick = () => sync()

function portrait(d) {
  const icon = document.createElementNS('http://www.w3.org/2000/svg','svg')
  icon.setAttribute('viewBox','85 60 440 280')
  icon.setAttribute('aria-hidden','true')
  const wing = $('#wingIcon').cloneNode(true)
  wing.removeAttribute('id')
  icon.append(wing)
  icon.style.filter = hue(d)
  return icon
}

function fighterCards(fighters) {
  const list = $('#fighters')
  const scroll = [list.scrollLeft,list.scrollTop]
  const focused = list.contains(document.activeElement)
  list.replaceChildren()
  $('#squadSize').textContent = fighters.length
  if (!fighters.length) list.textContent = 'Dodaj wyklutego smoka do drużyny.'
  for (const d of fighters) {
    const card = document.createElement('button')
    card.dataset.id = d.id
    card.setAttribute('aria-pressed',d.id===fighterId)
    card.innerHTML = '<div><b></b><em></em><span></span></div>'
    markCard(card,d)
    card.prepend(portrait(d))
    card.querySelector("div").append(qualityBadge(d.tier))
    card.querySelector('b').textContent = d.name+' #'+d.id
    card.querySelector('em').textContent = d.element+' · '+d.fame+' ★'
    card.onclick = () => arenaInfo(d.id)
    list.append(card)
  }
  list.scrollLeft = scroll[0]
  list.scrollTop = scroll[1]
  const selected = list.querySelector('[aria-pressed=true]')
  if (focused && selected) selected.focus({preventScroll:true})
  if (selected) {
    const box = selected.getBoundingClientRect(), outer = list.getBoundingClientRect()
    list.scrollLeft += Math.min(0,box.left-outer.left)+Math.max(0,box.right-outer.right)
    list.scrollTop += Math.min(0,box.top-outer.top)+Math.max(0,box.bottom-outer.bottom)
  }
}

function countdown() {
  if (!$('#arena').open || !state) return
  const byId = new Map(state.active.map(d=>[d.id,d]))
  for (const card of document.querySelectorAll('#fighters button')) {
    const d = byId.get(Number(card.dataset.id))
    const left = Math.max(0,Math.ceil(d.next_attack-time()))
    const label = card.querySelector('span')
    const status = left ? 'Za '+duration(left) : d.ready ? 'Zajęty' : 'Gotowy'
    if (label.textContent!==status) label.textContent = status
    label.className = left || d.ready ? 'waiting' : 'available'
    if (d.id!==fighterId) continue
    const text = left ? 'Atak za '+duration(left) : d.ready ? 'Smok wykonuje zadanie' : 'Gotowy do walki'
    if ($('#cooldown').textContent!==text) $('#cooldown').textContent = text
    $('#cooldown').className = label.className
    for (const button of document.querySelectorAll('#rivals button')) button.disabled = !!d.ready || left>0 || busy
  }
}

function stakes(rival) {
  return 'Wygrana +'+rival.gain+' ★ · Porażka '+(-rival.loss)+' ★'
}

function challenge(d,rival) {
  $('#pair').textContent = d.name+' #'+d.id+' kontra '+rival.name+' #'+rival.id
  $('#stakes').textContent = stakes(rival)
  const showSequence = move => {
    const i = state.moves.indexOf(move)
    const cycle = [...state.moves.slice(i),...state.moves.slice(0,i)]
    $('#sequence').textContent = cycle.map(key=>state.skills[key][0]).join(' → ')+' ↻'
  }
  $('#opening div').replaceChildren(...state.moves.map(move=>{
    const label = document.createElement('label')
    label.innerHTML='<input type="radio" name="opening"><span><b></b><em></em></span>'
    const radio = label.querySelector('input')
    radio.value = move
    radio.checked = move===d.opening
    radio.onchange = () => showSequence(move)
    label.querySelector('b').textContent = state.skills[move][0]+' · moc '+numberPL(d.combat[move])
    label.querySelector('em').textContent = state.skills[move][3]
    return label
  }))
  showSequence(d.opening)
  $('#confirmAttack').onclick = () => {
    $('#challenge').close()
    sync({action:'attack',id:d.id,target:rival.id,opening:$('#opening :checked').value})
  }
  $('#challenge').showModal()
}

async function listRivals(d) {
  const request = ++rivalRequest
  const list = $('#rivals')
  $('#rivalCount').textContent = ''
  list.textContent = d ? 'Szukam rywali…' : 'Brak zawodnika.'
  countdown()
  if (!d) return
  try {
    const response = await fetch('/arena/'+d.id+'/')
    if (response.redirected) return location.reload()
    if (!response.ok) throw Error()
    const {rivals} = await response.json()
    if (request!==rivalRequest) return
    list.replaceChildren()
    $('#rivalCount').textContent = rivals.length
    if (!rivals.length) list.textContent = 'Brak rywali w drużynach innych graczy.'
    for (const rival of rivals) {
      const row = document.createElement('div')
      row.innerHTML='<div><b></b><em></em><span></span></div><button>Atakuj</button>'
      row.prepend(portrait(rival))
      row.querySelector('b').textContent = rival.name+' #'+rival.id
      row.querySelector('em').textContent = rival.element+' · '+rival.fame+' ★'
      row.querySelector('span').textContent = stakes(rival)
      row.querySelector('button').onclick = () => challenge(d,rival)
      list.append(row)
    }
    countdown()
  } catch {
    if (request===rivalRequest) list.textContent = 'Nie udało się pobrać rywali. Odśwież listę.'
  }
}

function arenaInfo(id=fighterId) {
  if (!$('#arena').open) return
  const fighters = state.team
  const d = fighters.find(x=>x.id===id) || fighters[0]
  fighterId = d?.id
  fighterCards(fighters)
  $('#selectedFighter').hidden = !d
  if (d) {
    $('#fighterName').textContent = d.name+' #'+d.id
    $('#arenaInfo').replaceChildren(...Object.entries(state.skills).map(([key,[name]])=>{
      const cell = document.createElement('div')
      const score = document.createElement('b')
      score.textContent = combatValue(key,d.combat[key])
      cell.title = state.skills[key][3]
      cell.append(key==='fire'?'Zionięcie':name,score)
      return cell
    }))
  }
  listRivals(d)
  duelHistory()
}

function duelHistory() {
  const history = $('#duels')
  const previous = history.querySelector('[open]')?.dataset.date
  history.replaceChildren()
  if (!state.battles.length) history.textContent = 'Tutaj zobaczysz wyniki swoich pojedynków.'
  for (const battle of state.battles) {
    const row = document.createElement('details')
    row.dataset.date = battle.finished
    row.open = previous===battle.finished
    const summary = document.createElement('summary')
    const [winner, loser] = battle.fighters
    const [mine,other] = battle.won ? [winner,loser] : [loser,winner]
    summary.className = battle.won ? 'victory' : 'defeat'
    summary.innerHTML = '<b></b><div><span></span><em></em></div><b></b>'
    summary.querySelector('b').textContent = battle.won?'Wygrana':'Przegrana'
    summary.querySelector('span').textContent = mine.name+' #'+mine.id+' kontra '+other.name+' #'+other.id
    summary.querySelector('em').textContent = (battle.attacking===null?'':battle.attacking?'Atak · ':'Obrona · ')+new Date(battle.finished).toLocaleString('pl-PL')
    summary.lastElementChild.textContent = battle.fame_gained ? (battle.won?'+'+battle.fame_gained:String(-battle.fame_lost))+' ★' : '—'
    row.append(summary)
    if (battle.fame_gained) {
      const delta = document.createElement('p')
      delta.textContent = winner.name+' #'+winner.id+' +'+battle.fame_gained+' ★ · '+loser.name+' #'+loser.id+' '+(-battle.fame_lost)+' ★'
      row.append(delta)
    }
    for (const [index,hits] of battle.rounds.entries()) {
      const turn = document.createElement('p')
      turn.className = 'duelRound'
      const title = document.createElement('b')
      title.textContent = 'Runda '+(index+1)
      turn.append(title)
      for (const hit of hits) {
        const attacker = winner.id===hit.attacker ? winner : loser
        const line = document.createElement('span')
        const move = state.skills[hit.move]?.[0] || 'Cios'
        const effects = [hit.critical?'krytyk':'',hit.blocked?'blok':''].filter(Boolean)
        const result = hit.dodged ? 'unik rywala' : [...effects,'−'+numberPL(hit.damage)+' HP'].join(' · ')
        line.textContent = attacker.name+' #'+attacker.id+' · '+move+' · '+result+' · rywal ma '+numberPL(hit.remaining)+' HP'
        turn.append(line)
      }
      row.append(turn)
    }
    history.append(row)
  }
}


