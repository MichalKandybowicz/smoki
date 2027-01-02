let state, current, dragon, offset, toastTimer, socket, busy = false
const time = () => Date.now()/1000 + offset
const duration = s => Math.floor(s/60) + ':' + String(s%60).padStart(2,'0')

const ITEM_ART = new Map([
  ['Skóra','skora.svg'],
  ['Bryłka żelaza','zelazo.svg'],
  ['Bryłka srebra','srebro.svg'],
  ['Hełm — zbroja skórzana','leather-head.svg'],
  ['Korpus — zbroja skórzana','leather-body.svg'],
  ['Skrzydła — zbroja skórzana','leather-wings.svg'],
  ['Łapy — zbroja skórzana','leather-paws.svg'],
  ['Hełm — zbroja lamelowa','lamellar-head.svg'],
  ['Korpus — zbroja lamelowa','lamellar-body.svg'],
  ['Skrzydła — zbroja lamelowa','lamellar-wings.svg'],
  ['Łapy — zbroja lamelowa','lamellar-paws.svg'],
  ['Hełm — zbroja płytowa','plate-head.svg'],
  ['Korpus — zbroja płytowa','plate-body.svg'],
  ['Skrzydła — zbroja płytowa','plate-wings.svg'],
  ['Łapy — zbroja płytowa','plate-paws.svg'],
  ['Żywica','zywica.svg'],
  ['Bursztyn','bursztyn.svg'],
  ['Kryształ','krysztal.svg'],
  ['Perła','perla.svg'],
  ['Obsydian','obsydian.svg'],
  ['Rubin','rubin.svg'],
  ['Balsam leśny','balsam-lesny.svg'],
  ['Esencja wzrostu','esencja-wzrostu.svg'],
  ['Talizman bogactwa','talizman-bogactwa.svg'],
  ['Ognisty pył','ognisty-pyl.svg'],
  ['Lodowa sól','lodowa-sol.svg'],
  ['Leśny ekstrakt','lesny-ekstrakt.svg'],
  ['Mikstura potęgi','mikstura-potegi.svg'],
  ['Mikstura ochrony','mikstura-ochrony.svg'],
  ['Mikstura żywotności','mikstura-zywotnosci.svg']
])
function itemIcon(name,className='itemIcon') {
  const filename = ITEM_ART.get(name)
  const icon = document.createElement(filename?'img':'span')
  icon.className = className
  icon.setAttribute('aria-hidden','true')
  if (filename) {
    icon.src = '/static/items/'+filename
    icon.alt = ''
    icon.loading = 'lazy'
  } else icon.textContent = '◇'
  return icon
}

let reportRequest = 0
async function showReports(page=1) {
  const request = ++reportRequest
  const filters = $('#filters')
  const params = new URLSearchParams(filters ? new FormData(filters) : [])
  params.set('page',page)
  const report = location.hash.match(/^#raporty\/(\d+)$/)
  if (report) { params.delete('dragon'); params.delete('location'); params.set('report',report[1]) }
  try {
    const response = await fetch('/reports/?'+params)
    if (response.redirected) return location.reload()
    if (!response.ok) throw Error()
    const html = await response.text()
    if (request!==reportRequest) return
    $('#history').innerHTML = html
    $('#filters').onchange = () => showReports()
    $('#filters').onsubmit = e => e.preventDefault()
    document.querySelectorAll('[data-page]').forEach(button=>{
      button.onclick = () => showReports(button.dataset.page)
    })
  } catch {
    notify('Nie udało się pobrać raportów.')
  }
}

let rankingRequest = 0
async function showRanking(page=1) {
  const request = ++rankingRequest
  try {
    const response = await fetch('/ranking/?page='+page)
    if (response.redirected) return location.reload()
    if (!response.ok) throw Error()
    const html = await response.text()
    if (request!==rankingRequest) return
    $('#standings').innerHTML = html
    document.querySelectorAll('[data-rank]').forEach(button=>{
      button.onclick = () => {showRanking(button.dataset.rank); window.scrollTo(0,0)}
    })
  } catch {
    notify('Nie udało się pobrać rankingu.')
  }
}

const menuToggle = $('#menuToggle')
function closeMenu() {
  menuToggle.setAttribute('aria-expanded','false')
}
menuToggle.onclick = () => menuToggle.setAttribute('aria-expanded',menuToggle.getAttribute('aria-expanded')!=='true')
$('#menu').addEventListener('click',closeMenu)
document.addEventListener('click',e=>{
  if (!e.target.closest('#navigation,#menuToggle')) closeMenu()
})
document.addEventListener('keydown',e=>{
  if (e.key==='Escape' && menuToggle.getAttribute('aria-expanded')==='true') {
    closeMenu()
    menuToggle.focus()
  }
})
document.addEventListener('focusin',e=>{
  if (!e.target.closest('#navigation,#menuToggle')) closeMenu()
})
matchMedia('(max-width:980px)').addEventListener('change',closeMenu)

function navigate() {
  closeMenu()
  document.querySelectorAll('dialog[open]').forEach(dialog=>dialog.close())
  const panels = [...document.querySelectorAll('[data-view]')]
  if (location.hash==='#gniazdo/druzyna') history.replaceState(null,'','#gniazdo')
  if (location.hash==='#magazyn') history.replaceState(null,'','#gniazdo/jaja')
  const [view,tab] = location.hash.slice(1).split('/')
  const active = panels.find(p=>p.dataset.view===view) || panels[0]
  if (active.dataset.view==='gniazdo') {
    nestTab = Object.keys(nestRoutes).find(label=>nestRoutes[label]===tab) || 'Smoki'
    if (state) renderNest()
  }
  if (active.dataset.view==='rzemioslo') {
    craftPlace = tab==='workshop' ? 'workshop' : 'alchemy'
    $('#craftTitle').textContent = craftPlace==='workshop' ? 'Warsztat' : 'Alchemik'
    if (state) workshop()
  }
  if (active.dataset.view==='bazar') marketTab(tab==='smoki')
  panels.forEach(panel=>panel.hidden=panel!==active)
  document.querySelector('.layout > aside').hidden = active.dataset.view==='gniazdo' && nestTab==='Smoki'
  document.querySelectorAll('#menu a, #reportsLink').forEach(link=>{
    if (link.hash==='#'+active.dataset.view) link.setAttribute('aria-current','page')
    else link.removeAttribute('aria-current')
  })
  if (active.dataset.view==='wyprawy' && dragon && !dragon.team) {
    const flyer = state.team.find(d=>d.stage)
    if (flyer) { current=flyer.id; render() }
  }
  if (active.dataset.view==='profil') showPlayerProfile(tab)
  if (active.dataset.view==='ranking') showRanking()
  if (active.dataset.view==='raporty') showReports()
  window.scrollTo(0,0)
}
window.addEventListener('hashchange',navigate)

function notify(text) {
  clearTimeout(toastTimer)
  const host = $('dialog[open]') || document.body
  host.append($('output'))
  $('output').textContent = text
  $('output').hidden = false
  toastTimer = setTimeout(() => $('output').hidden = true, 4500)
}

// Reuse the same key if the server committed but the response was lost.
const pendingOperations = new Map(JSON.parse(sessionStorage.getItem('pendingOperations') || '[]'))
function operationKey(data) {
  const key = JSON.stringify(data)
  if (!pendingOperations.has(key)) {
    const bytes = crypto.getRandomValues(new Uint8Array(16))
    const token = Array.from(bytes, byte=>byte.toString(16).padStart(2,'0')).join('')
    pendingOperations.set(key,token)
    sessionStorage.setItem('pendingOperations',JSON.stringify([...pendingOperations]))
  }
  return pendingOperations.get(key)
}
let pendingRefresh = false, nextDeadline = Infinity
async function sync(data) {
  if (busy) return
  busy = true
  try {
    const response = await fetch('/state/', data ? {
      method:'POST', body:new URLSearchParams({token:operationKey(data),...data}),
      headers:{'X-CSRFToken':$('[name=csrfmiddlewaretoken]').value}
    } : {})
    if (response.redirected) return location.reload()
    const result = await response.json()
    if (data && (response.ok || response.status===400)) {
      pendingOperations.delete(JSON.stringify(data))
      sessionStorage.setItem('pendingOperations',JSON.stringify([...pendingOperations]))
    }
    if (result.error) {
      if (data?.action==='attack') setTimeout(()=>sync(),100)
      return notify(result.error)
    }
    state = result
    renderInbox(result.notifications)
    offset = state.now - Date.now()/1000
    nextDeadline = Math.min(...state.dragons.map(d=>d.ready).filter(t=>t>state.now), ...state.auctions.filter(a=>a.active).map(a=>Date.parse(a.ends)/1000))
    const focus = data?.action==='craft' && data.key!=='growth' ? null : state.selected
    current = focus || state.dragons.find(x=>x.id===current)?.id ||
      state.dragons.find(x=>x.team && !x.listed)?.id || state.dragons.find(x=>x.stage)?.id || state.dragons.find(x=>!x.stored)?.id || state.dragons[0]?.id
    if (data?.action==='fly' && !dispatching) $('#dispatch').close()
    if (data?.action==='release') profile.close()
    if (data?.action === 'breed') {
      $('#breed').reset()
      $('#breed').dataset.attempt=state.breeding_id
    }
    if (data?.action === 'buy') $('#egg').closest('dialog').close()
    render()
    if (state.selected && ['breed','buy'].includes(data?.action) || (data?.action==='use_item' && data.key==='growth')) openProfile()
    if (data?.action==='attack') arenaTab(true)
    if (state.message) notify(state.message)
  } catch {
    notify('Brak połączenia. Odśwież stronę.')
  } finally {
    busy = false
    if (pendingRefresh) {
      pendingRefresh = false
      sync()
    }
  }
}

function preview(d) {
  $('#perks').replaceChildren(...[0,1,2].map(i=>{
    const perk = d.perks[i]
    const button = document.createElement('button')
    button.className = perk ? 'perk' : 'perk locked'
    button.textContent = perk ? perk.icon+' '+perk.name : '◇ Ukryty'
    const tip = document.createElement('span')
    tip.id = 'perk-tip-'+i
    tip.role = 'tooltip'
    tip.textContent = perk?.description || [
      'Odkryjesz po wykluciu.', 'Odkryjesz na etapie młodego smoka.', 'Odkryjesz po osiągnięciu dorosłości.'
    ][i]
    button.setAttribute('aria-describedby',tip.id)
    button.onclick = () => button.focus()
    button.append(tip)
    return button
  }))
  const parents = $('#parents')
  parents.replaceChildren()
  for (const [label,id,unknown] of [['Matka',d.mother,'nieznana'],['Ojciec',d.father,'nieznany']]) {
    const row = document.createElement('div')
    row.textContent = label+' · '
    parents.append(row)
    const parent = state.dragons.find(x=>x.id===id)
    if (!parent) {
      const old = d.former_parents.find(x=>x.id===id)
      if (!old) { row.append(unknown); continue }
      const link = document.createElement('button')
      link.textContent = (id===d.mother?'♀ ':'♂ ')+old.name+' #'+old.id+' · na wolności'
      link.onclick = () => {
        $('#ancestor h2').textContent = old.name+' · '+old.age
        $('#ancestor p').textContent = [old.element,'T'+old.quality.tier+' '+old.quality.name,'Siła '+old.strength,'Szybkość '+old.speed,
          'Szczęście '+old.luck,'Obrona '+old.defense,'Wytrzymałość '+old.stamina,...old.perks].join(' · ')
        $('#ancestor').showModal()
      }
      row.append(link)
      continue
    }
    const button = document.createElement('button')
    button.textContent = (parent.sex==='F'?'♀ ':'♂ ')+parent.name+' #'+parent.id
    button.onclick = () => selectDragon(parent)
    row.append(button)
  }
}

function selectDragon(d) {
  current=d.id
  render()
  openProfile()
}

let recipient
let craftPlace = 'alchemy'
function workshop() {
  $('#recipes').replaceChildren(...Object.entries(state.recipes).filter(([,r])=>(r.category || 'alchemy')===craftPlace).map(([key,recipe])=>{
    const card = document.createElement('article')
    card.innerHTML = '<h3></h3><p></p><ul></ul><button>Wytwórz</button><em></em>'
    card.prepend(itemIcon(recipe.name,'recipeIcon'))
    card.querySelector('h3').textContent = recipe.name
    card.querySelector('p').textContent = recipe.effect
    let missing = false
    for (const item of recipe.items) {
      const row = document.createElement('li')
      const amount = state.inventory[item] || 0
      const place = state.active[0]?.routes.find(r=>r.item===item)
      row.append(itemIcon(item,'ingredientIcon'))
      const label = document.createElement('span')
      label.textContent = item+' '+amount+'/1 · '+(place?.name || 'Warsztat lub giełda')
      row.append(label)
      if (!amount) { missing=true; row.className='missing' }
      card.querySelector('ul').append(row)
    }
    const button = card.querySelector('button')
    if (recipe.category==='workshop') button.textContent='Wytwórz'
    button.disabled = missing
    card.querySelector('em').textContent = missing?'Brakuje składników.':''
    button.onclick = () => sync({action:'craft',key})
    return card
  }))
}

const profile = $('#dragonProfile')
function openProfile() {
  if (!profile.open) profile.showModal()
  profile.scrollTop = 0
}
$('#goMap').onclick = $('#backEggs').onclick = () => profile.close()
$('#firstEgg').onclick = () => { location.hash='gniazdo/jaja' }
$('#alchemyGate').onclick = () => { location.hash='rzemioslo/alchemy' }
$('#smithGate').onclick = () => { location.hash='rzemioslo/workshop' }
$('#marketGate').onclick = () => { location.hash='bazar' }
function fighterSelect(selector, id) {
  const available = state.team.filter(d=>d.stage)
  const fighter = available.find(d=>d.id===id) || available[0]
  const select = $(selector)
  select.replaceChildren(...available.map(d=>new Option(
    d.name+' #'+d.id+' · '+d.fame+' ★'+(d.ready?' · Zajęty':''), d.id,false,d===fighter)))
  select.disabled = !fighter
  return fighter
}

function showTrainer(id) {
  trainingInfo(id)
  $('#trainer').showModal()
  $('#trainer').scrollTop=0
}
$('#trainerGate').onclick = () => showTrainer(current)
$('#profileTrain').onclick = () => {profile.close(); showTrainer(current)}
$('#trainee').onchange = e => trainingInfo(Number(e.target.value))
function combatValue(skill,value) {
  return numberPL(value)+(state.percent_stats.includes(skill)?'%':'')
}

function trainingInfo(id) {
  const d = fighterSelect('#trainee',id)
  const reason = !d ? 'Dodaj wyklutego smoka do drużyny.' : d.ready ? 'Smok jest zajęty.' : ''
  $('#trainingInfo').textContent = 'Złoto · '+numberPL(state.gold)+(reason?' · '+reason:'')
  $('#priceGuide div').replaceChildren(...state.training.map((cost,i)=>{
    const price = document.createElement('span')
    price.textContent = 'Poz. '+(i+1)+' · '+numberPL(cost)+' ◉'
    return price
  }))
  const list = $('#trainingList')
  list.replaceChildren()
  if (!d) return
  const techniques = [...state.moves,'block','dodge']
  const attributes = Object.keys(state.skills).filter(k=>!techniques.includes(k))
  for (const [title,skills] of [['Ciosy i obrona',techniques],['Atrybuty bojowe',attributes]]) {
    const group = document.createElement('section')
    const heading = document.createElement('h3')
    heading.textContent = title
    group.append(heading)
    for (const skill of skills) {
      const [name,,,info] = state.skills[skill]
      const level = d.levels[skill] || 0
      const cost = d.training_options[skill].cost
      const gain = d.training_options[skill].gain
      const row = document.createElement('div')
      row.className='lesson'
      row.innerHTML='<b></b><span></span><em></em><div><label></label><progress></progress></div><button></button>'
      row.querySelector('b').textContent = name
      const value = d.combat[skill]
      row.querySelector('span').textContent = combatValue(skill,value)+(cost?' → '+combatValue(skill,value+gain):'')
      row.querySelector('em').textContent = info
      const meter = row.querySelector('progress')
      meter.max = level + 1
      meter.value = level
      meter.id = 'level-'+skill
      const label = row.querySelector('label')
      label.htmlFor = meter.id
      label.textContent = 'Punkty treningu: '+level
      const button = row.querySelector('button')
      button.disabled = !!reason || !cost || state.gold<cost
      button.textContent = cost ? 'Trenuj · '+numberPL(cost)+' ◉' : 'Maksimum'
      button.setAttribute('aria-label',name+' · '+button.textContent)
      button.onclick = () => sync({action:'train',skill,id:d.id})
      if (cost>state.gold) {
        const missing = document.createElement('em')
        missing.className = 'shortfall'
        missing.textContent = 'Brakuje '+numberPL(cost-state.gold)+' złota'
        row.append(missing)
      }
      group.append(row)
    }
    list.append(group)
  }
}

function arenaSummary() {
  const available = state.team.filter(d=>d.stage && !d.ready && d.next_attack<=time()).length
  const label = 'Gotowe do walki: '+available
  if ($('#arenaSummary').textContent!==label) $('#arenaSummary').textContent=label
}

function village() {
  $('#trainerSummary').textContent = 'Trening od '+state.training[0]+' złota'
  const count = Object.values(state.inventory).reduce((sum,quantity)=>sum+quantity,0)
  $('#marketSummary').textContent = 'Surowce w magazynie: '+count
  const recipes = Object.values(state.recipes).filter(r=>r.category==='workshop')
  const ready = recipes.filter(r=>r.items.every(item=>state.inventory[item]>0))
  $('#smithSummary').textContent = 'Składniki na receptury: '+ready.length+' / '+recipes.length
  trainingInfo(Number($('#trainee').value))
  arenaInfo()

}

function renderEquipment(d, equipment) {
  equipment.replaceChildren()
  equipment.className = 'equipmentSlots'
  for (const [slot,label] of Object.entries({head:'Hełm',body:'Korpus',wings:'Skrzydła',paws:'Łapy'})) {
    const row = document.createElement('div')
    row.className = 'equipmentSlot'
    const current = state.recipes[d.equipment[slot]]
    const button = document.createElement('button')
    button.type = 'button'
    button.className = 'equipmentSquare'+(current?' equipped':'')
    button.disabled = !d.stage || !!d.ready
    button.title = current ? current.name : 'Załóż: '+label
    button.setAttribute('aria-label', label+': '+(current ? current.name+'. Zmień lub zdejmij' : 'Pusty slot. Załóż zbroję'))
    button.setAttribute('aria-haspopup', 'dialog')
    if (current) button.append(itemIcon(current.name, 'equipmentIcon'))
    else button.textContent = '+'
    const caption = document.createElement('small')
    caption.textContent = label
    button.onclick = () => {
      const picker = document.createElement('dialog')
      picker.className = 'equipmentPicker'
      picker.setAttribute('aria-label', 'Wybierz zbroję: '+label)
      const heading = document.createElement('h2')
      heading.textContent = label+' · '+d.name
      const close = document.createElement('button')
      close.textContent = 'Zamknij'
      close.onclick = () => picker.close()
      picker.append(heading, close)
      const choices = document.createElement('div')
      choices.className = 'equipmentChoices'
      const choose = (key, name, amount) => {
        const option = document.createElement('button')
        option.type = 'button'
        if (key) option.append(itemIcon(name, 'equipmentIcon'))
        option.append(document.createTextNode(name+(amount?' × '+amount:'')))
        option.onclick = () => {
          picker.close()
          sync({action:'equip', id:d.id, slot, key})
        }
        choices.append(option)
      }
      for (const [key,recipe] of Object.entries(state.recipes)) {
        if (recipe.slot===slot && state.inventory[recipe.name]>0) choose(key, recipe.name, state.inventory[recipe.name])
      }
      if (!choices.children.length) {
        const empty = document.createElement('p')
        empty.textContent = 'Brak pasującej zbroi w skarbcu. Wytwórz ją w warsztacie.'
        choices.append(empty)
      }
      if (current) choose('', 'Zdejmij: '+current.name)
      picker.append(choices)
      picker.onclose = () => { picker.remove(); button.focus() }
      document.body.append(picker)
      picker.showModal()
    }
    row.append(button, caption)
    equipment.append(row)
  }
}

function profileStats(d) {
  renderEquipment(d, $('#equipment'))
  markCard($('.identity'),d)
  $('#rarity').replaceChildren(qualityBadge(d.tier))
  $('#created').textContent = 'Utworzenie jaja · '+(d.created_at?new Date(d.created_at).toLocaleString('pl-PL'):'data nieznana')
  $('#profileId').textContent = (d.stage?'PROFIL SMOKA':'JAJO')+' #'+d.id
  $('#age').textContent = d.age+' · etap '+(d.stage+1)+'/4'
  $('#name').textContent = d.name
  $('#fame').hidden = !d.stage
  $('#fame').textContent = 'Sława · '+d.fame+' ★'
  $('#type').textContent = [d.sex==='F'?'♀ Samica':'♂ Samiec','Żywioł: '+d.element].join('   ·   ')
  $('#potionEffects').textContent = (d.potions || []).map(p=>p.name+' · '+p.label+' +30% · do '+new Date(p.expires*1000).toLocaleString('pl-PL')).join(' | ')
  $('#charm').hidden = !d.gold_charm
  $('#health').hidden = !d.stage
  $('#backEggs').hidden = !d.stored
  $('#goMap').hidden = !d.team || !d.stage || !!d.ready || !d.routes.some(r=>r.damage<=d.hp)
  $('#action').classList.toggle('ghost',!$('#goMap').hidden)
  $('#hpValue').textContent = d.hp+' / '+d.max_hp+' HP'
  $('#hp').max = d.max_hp
  $('#hp').value = d.hp
  $('#hp').style.setProperty('--healthColor',d.hp/d.max_hp<=.25?'#fa8978':d.hp/d.max_hp<=.5?'#efc477':'#6addba')
  $('#flightSlots').textContent = d.stage ? 'Miejsca na łupy: '+d.stage : 'Przed wykluciem'
  $('#progressHint').textContent = d.stage===3 ? 'Pełny rozwój · kolejnych etapów już nie ma.' :
    'Następny etap: +1 do każdej statystyki i +29 HP.'
  const stats = [
    ['Siła',d.strength,'+'+Math.round(d.strength)+' złota za lot'],
    ['Szybkość',d.speed,'−'+numberPL(d.speed*2)+'% czasu lotu'],
    ['Szczęście',d.luck,numberPL(d.luck*5)+'% na łup w każdym miejscu'],
    ['Obrona',d.defense,'Do −'+Math.round(d.defense)+' HP za lot'],
    ['Wytrzymałość',d.stamina,'+'+numberPL(d.stamina*4)+' HP i szybsza regeneracja']
  ]
  $('#stats').replaceChildren(...stats.map(([name,value,effect])=>statRow(name,value,effect)))
  $('#combatPanel').hidden = !d.stage
  $('#profile').hidden = !d.stage
  $('#profileTrain').hidden = $('#profileArena').hidden = !d.team
  $('#profileArena').onclick = () => {profile.close(); openArena(d.id)}
  const effects = {
    attack:'Obrażenia przed redukcją', armor:'Redukcja obrażeń na cios',
    initiative:'Szansa na pierwszy cios', critical:'Szansa na podwójne obrażenia',
    vitality:'Zdrowie na początku walki', fire:'Moc zionięcia', bite:'Moc ugryzienia',
    claws:'Moc pazurów', block:'Szansa na połowę obrażeń', dodge:'Szansa na uniknięcie ciosu'
  }
  $('#combatStats').replaceChildren(...Object.entries(state.skills).map(([skill,[name]])=>{
    const row = statRow(name,combatValue(skill,d.combat[skill]),effects[skill])
    const level = d.levels[skill] || 0
    const training = document.createElement('span')
    training.textContent = 'Punkty treningu: '+level
    training.title = 'Poziom treningu'
    training.setAttribute('aria-label',training.textContent)
    row.append(training)
    return row
  }))
}

function statRow(name,value,effect) {
  const row = document.createElement('div')
  row.className = 'statRow'
  for (const [tag,content] of [['span',name],['b',value],['em',effect]]) {
    const cell = document.createElement(tag)
    cell.textContent = typeof content==='number'?numberPL(content):content
    row.append(cell)
  }
  return row
}

function renderInventory() {
  const recipients = state.dragons.filter(d=>!d.listed)
  const subject = recipients.find(d=>d.id===recipient) || recipients[0]
  const select = $('#recipient')
  select.replaceChildren(...recipients.map(d=>new Option(d.name+' · '+d.age,d.id,false,d.id===subject?.id)))
  select.disabled = !subject
  select.onchange = () => { recipient=Number(select.value); renderInventory() }
  $('#inventoryEquipment').replaceChildren()
  if (subject) renderEquipment(subject, $('#inventoryEquipment'))
  const items = $('#items')
  const inventory = Object.entries(state.inventory).filter(([,amount])=>amount>0)
  items.className = 'inventoryItems'+(inventory.length?'':' empty')
  if (!inventory.length) {
    items.textContent = 'Pusto. Wyślij smoka po pierwsze łupy.'
    return
  }
  items.replaceChildren(...inventory.map(([name,amount])=>{
    const entry = document.createElement('span')
    entry.className = 'inventoryItem'
    entry.append(itemIcon(name,'inventoryIcon'),document.createTextNode(name+' × '+amount))
    const description = document.createElement('p')
    const recipe = Object.values(state.recipes).find(recipe=>recipe.name===name)
    const uses = Object.values(state.recipes).filter(recipe=>recipe.items.includes(name)).map(recipe=>recipe.name)
    description.textContent = recipe?.effect || (uses.length ? 'Składnik receptur: '+uses.join(', ')+'.' : 'Surowiec z wypraw przeznaczony do handlu.')
    entry.append(description)
    const key = Object.keys(state.recipes).find(key=>state.recipes[key].name===name)
    if (recipe && (recipe.slot || ['heal','growth','charm','might','guard','life'].includes(key))) {
      const button = document.createElement('button')
      button.textContent = recipe.slot ? 'Załóż' : 'Użyj'
      button.disabled = !subject || (recipe.slot ? !subject.stage || !!subject.ready : !!subject.blocked[key])
      button.title = subject?.blocked[key] || ''
      button.onclick = () => sync({action:recipe.slot?'equip':'use_item',id:subject.id,key,...(recipe.slot?{slot:recipe.slot}:{})})
      entry.append(button)
    }
    return entry
  }))
}

function render() {
  if (dragon?.id!==current) $('#profile').open=false
  dragon = state.dragons.find(d => d.id === current)
  const d = dragon
  $('#gold').textContent = '◉ ' + state.gold
  roster()
  village()
  family()
  renderExchange()
  renderNest()
  renderInventory()
  if (!d) { profile.close(); $('#itineraries').replaceChildren(); $('#flights').replaceChildren(); workshop(); return }
  preview(d)
  workshop()
  profileStats(d)
  $('#shell').style.display = d.stage ? 'none' : ''
  $('#dragon').style.display = d.stage ? 'block' : 'none'
  $('#dragon').setAttribute('transform', 'translate(300 310) scale('+(0.38+d.stage*.18)+') translate(-300 -310)')
  $('#creature').style.filter = 'hue-rotate('+({Las:-30,Lód:40,Ogień:210}[d.element])+'deg)'
  const reason = d.ready ? 'Najpierw zakończ bieżące zadanie.' :
    state.dragons.length===1 ? 'Przed uwolnieniem ostatniego smoka zdobądź jajo.' : ''
  $('#releaseHelp').textContent = reason
  $('#release').disabled = !!reason
  $('#release').onclick = () => {
    if (confirm('Uwolnić smoka „'+d.name+'” (#'+d.id+')? Zwolnisz jedno miejsce. Smoka nie będzie można odzyskać.')) {
      sync({action:'release',id:d.id})
    }
  }
  const rest = $('#rest')
  rest.hidden = !d.team || !d.stage || !!d.ready || d.hp===d.max_hp
  rest.textContent = 'Odpocznij · '+duration(d.rest_seconds)
  rest.onclick = () => sync({action:'rest',id:d.id})
  expeditions()
  tick()
}

function finishLabel(d) {
  if (d.resting) return 'Zakończ odpoczynek'
  if (d.destination) return 'Odbierz łupy'
  return d.stage ? 'Zakończ wzrost' : 'Wykluj smoka'
}

function rosterStatus(d, now) {
  if (!d.ready) return d.routes.some(r=>r.damage<=d.hp) ? 'Wolny' : 'Potrzebuje odpoczynku'
  const left = Math.ceil(d.ready-now)
  if (left<=0) return finishLabel(d)
  const activity = d.destination ? 'Wyprawa' : d.resting ? 'Odpoczynek' : d.stage ? 'Wzrost' : 'Inkubacja'
  return activity+' · '+duration(left)
}

function tick() {
  if (state) auctionTimers()
  // Catch missed timer events after sleep or a WebSocket disconnect.
  if (!busy && time() > nextDeadline + 1) {
    nextDeadline = time() + 10
    sync()
  }
  document.querySelectorAll('[data-hatchery-ready]').forEach(button=>{
    const left = Math.max(0, Math.ceil(Number(button.dataset.hatcheryReady)-time()))
    button.disabled = left > 0
    button.textContent = left ? 'Inkubacja · '+duration(left) : 'Zakończ wyklucie'
  })
  if (!dragon) return
  const now = time()
  document.querySelectorAll('[data-dragon-status]').forEach(label=>{
    const d = state.dragons.find(d=>String(d.id)===label.dataset.dragonStatus)
    if (d) label.textContent = d.listed ? 'Na giełdzie' : rosterStatus(d,now)
  })
  document.querySelectorAll('#roster em').forEach((label,i)=>{
    const text = rosterStatus(state.team[i],now)
    if (label.textContent!==text) label.textContent = text
  })
  const d = dragon, btn = $('#action')
  const left = Math.max(0, Math.ceil(d.ready-time()))
  const route = d.routes.find(r=>r.key===d.destination)
  const attackLeft = Math.max(0, Math.ceil(d.next_attack-time()))
  $('#attackTime').textContent = !d.team ? 'Poza drużyną' : attackLeft ? 'Atak za '+duration(attackLeft) : d.ready ? 'Smok zajęty' : 'Atak dostępny'
  $('#attackTime').className = !d.team || attackLeft || d.ready ? 'waiting' : 'available'
  $('#status').textContent = left ? (d.resting?'Odpoczynek':route?.name || (d.stage?'Wzrost':'Inkubacja'))+' · '+duration(left)
    : d.ready ? (route ? 'Powrót z wyprawy · '+route.name : d.resting ? 'Odpoczynek zakończony' : d.stage ? 'Wzrost zakończony' : 'Jajo gotowe do wyklucia') : d.stage ? (d.routes.some(r=>r.damage<=d.hp)?'Gotowy do wyprawy':'Smok potrzebuje odpoczynku') : 'Rozpocznij inkubację, aby wykluć smoka.'
  btn.hidden = left>0 || (!d.ready && d.stage===3)
  const locked = d.listed
  if (locked) $('#status').textContent = 'Trwa aukcja.'
  countdown()
  arenaSummary()
  flightTimers()
  btn.disabled = left>0 || locked
  btn.textContent = d.ready ? finishLabel(d)
    : ['Rozpocznij inkubację · 20 s','Rozwijaj · 1 min','Rozwijaj · 2 min'][d.stage] || ''
  btn.onclick = () => sync({action:d.resting?'rest':route?'collect':'grow',id:d.id})

}


function roster() {
  state.active = state.dragons.filter(d=>!d.stored && !d.listed)
  state.team = state.active.filter(d=>d.stage && d.team)
  const eggs = state.dragons.filter(d=>!d.stage)
  $('#hatcheryCount').textContent = eggs.filter(d=>d.ready).length+' / '+state.hatchery_slots
  $('#expandHatchery').textContent = state.hatchery_price === null ? 'Wszystkie miejsca wykupione' : '+ Miejsce · '+state.hatchery_price+' ◉'
  $('#expandHatchery').disabled = state.hatchery_price === null || state.gold < state.hatchery_price
  $('#capacity').textContent = state.dragons.length + ' / ' + state.capacity
  $('#expand').textContent = '+ Miejsce · '+state.slot_price+' ◉'
  $('#expand').disabled = state.gold < state.slot_price
  function entry(d) {
    const button = document.createElement('button')
    const details = document.createElement('span')
    const name = document.createElement('b')
    name.textContent = (d.sex==='F'?'♀ ':'♂ ')+d.name
    details.append(name)
    if (d.stage) {
      button.append(portrait(d))
      const meter = document.createElement('progress')
      meter.max = d.max_hp
      meter.value = d.hp
      meter.title = d.hp+' / '+d.max_hp+' HP'
      meter.setAttribute('aria-label','Zdrowie '+d.name)
      meter.style.accentColor = d.hp/d.max_hp <= .25 ? '#f18574' : d.hp/d.max_hp <= .5 ? '#eec070' : '#74d9b4'
      details.append(meter)
    } else {
      const icon = document.createElementNS('http://www.w3.org/2000/svg','svg')
      icon.setAttribute('aria-hidden','true')
      icon.setAttribute('viewBox','185 95 230 230')
      const egg = $('#eggIcon').cloneNode(true)
      egg.removeAttribute('id')
      icon.append(egg)
      icon.style.filter = hue(d)
      button.append(icon)
      button.classList.add('eggCardProfile')
      const info = document.createElement('em')
      info.textContent = d.element+' · T'+d.tier+' · #'+d.id
      const stats = document.createElement('span')
      stats.className = 'eggBaseStats'
      const heading = document.createElement('span')
      heading.className = 'eggStatsHeading'
      heading.textContent = 'Statystyki bazowe'
      stats.append(heading)
      for (const [label,values] of [['Wyprawy',d.base_attributes],['Walka',d.base_combat]]) {
        const row = document.createElement('span')
        const title = document.createElement('span')
        title.textContent = label
        const value = document.createElement('strong')
        value.textContent = numberPL(Object.values(values).reduce((sum,value)=>sum+value,0))
        row.append(title,value)
        stats.append(row)
      }
      details.append(info,stats)
    }
    if (d.stage && !d.stored) {
      const status = document.createElement('em')
      if (d.destination) status.title = d.routes.find(r=>r.key===d.destination)?.name || ''
      details.append(status)
    }
    button.append(details)
    button.setAttribute('aria-haspopup','dialog')
    button.setAttribute('aria-pressed',d.id===current)
    markCard(button,d)
    button.onclick = () => selectDragon(d)
    return button
  }
  $('#roster').replaceChildren(...state.team.map(entry))
  if (!state.team.length) $('#roster').textContent = 'Dodaj smoka w gnieździe, w zakładce Smoki.'
  $('#teamCount').textContent = state.team.length+' / 6'
  const incubating = eggs.filter(d=>d.ready)
  const storedEggs = eggs.filter(d=>!d.ready)
  $('#hatcheryList').replaceChildren(...incubating.map(d=>{
    const row = document.createElement('section')
    const finish = control('Inkubacja',()=>sync({action:'grow',id:d.id}),true)
    finish.dataset.hatcheryReady = d.ready
    row.append(entry(d),finish)
    return row
  }))
  for (let i=incubating.length; i<state.hatchery_slots; i++) {
    const empty = document.createElement('section')
    empty.className = 'emptyHatcherySlot'
    empty.textContent = 'Wolne miejsce w wylęgarni'
    $('#hatcheryList').append(empty)
  }
  const search = $('#searchEgg')
  search.hidden = storedEggs.length<5
  if (search.hidden) search.value=''
  search.oninput = () => {
    const query = search.value.trim().toLocaleLowerCase('pl')
    const found = storedEggs.filter(x=>[x.name,x.element,'T'+x.tier,state.genetics.tiers[x.tier].name].join(' ').toLocaleLowerCase('pl').includes(query))
    $('#eggList').replaceChildren(...found.map(d=>{
      const row = document.createElement('section')
      row.append(entry(d))
      if (d.listed) {
        const status = document.createElement('span')
        status.className = 'eggMarketStatus'
        status.textContent = 'Na giełdzie'
        row.append(status)
      }
      else row.append(
        control('Przenieś do wylęgarni',()=>sync({action:'grow',id:d.id}),incubating.length>=state.hatchery_slots),
        control('Wystaw na aukcji',()=>{
          location.hash = 'bazar/smoki'
          $('#listing').elements.id.value = String(d.id)
          $('#listing').closest('details').open = true
          $('#listing').elements.price.focus()
        }),
        control('Oddaj do hodowli',()=>{
        if (confirm('Oddać bezpłatnie jajo „'+d.name+'”? Nie będzie można go odzyskać.'))
          sync({action:'surrender',id:d.id,confirmed:'yes'})
      }))
      return row
    }))
    if (!found.length) $('#eggList').textContent = storedEggs.length?'Brak pasujących jaj.':'Brak jaj. Kup jajo lub wybierz parę w zakładce Rozmnażanie.'
  }
  search.oninput()
}

function hue(d) {
  return 'hue-rotate('+({Las:-30,Lód:40,Ogień:210}[d.element])+'deg)'
}

$('#expand').onclick = () => {
  if (confirm('Kupić jedno dodatkowe miejsce za '+state.slot_price+' złota?')) sync({action:'expand'})
}

$('#egg').onsubmit = e => {
  e.preventDefault()
  sync({action:'buy',name:$('#egg input').value})
}
function connect() {
  socket = new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/ws/events/')
  socket.onmessage = e => {
    const event = JSON.parse(e.data)
    if (event.message) notify(event.message)
    if (busy && event.type !== 'refresh') pendingRefresh = true
    if (location.hash==='#ranking') showRanking()
    sync()
  }
  socket.onclose = () => setTimeout(connect,4000)
}
navigate()
sync()
connect()
setInterval(tick,500)

$('#expandHatchery').onclick = () => sync({action:'expand_hatchery'})
