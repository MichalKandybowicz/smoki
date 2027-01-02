const regions = {
  skory: 'W leśnych ostępach można zdobyć skórę potrzebną do wykonania zbroi.',
  zelazo: 'W głębi kopalni można znaleźć bryłki żelaza do wykonania zbroi.',
  srebro: 'W srebrnej kopalni czeka kruszec potrzebny do wykonania zbroi płytowej.',
  las: 'Pod koronami starych sosen błyszczą krople żywicy. Krótki lot w sam raz dla pisklęcia.',
  rzeka: 'Po nocnej burzy nurt odsłania kawałki bursztynu u stóp wodospadu.',
  gory: 'Za śnieżną przełęczą widać wejście do jaskini pełnej lodowych kryształów.',
  morze: 'Między wrakami statków kryją się ławice perłopławów. Gęsta mgła utrudnia powrót.',
  wulkan: 'Na zboczach góry stygną strumienie lawy. W popiele połyskują odłamki obsydianu.',
  wyspy: 'Daleko za horyzontem wyrastają z fal skalne iglice. Rubiny można znaleźć w szczelinach klifów.'
}

const multiplier = percent => '×'+(1+percent/100).toLocaleString('pl-PL',{maximumFractionDigits:2})
const earnings = r => r.gold+'–'+r.max_gold+' złota'
const travel = r => duration(r.seconds)+' · −'+r.damage+' HP'
let destination
let dispatching = false
const selectedFlyers = new Set()
let flyerChoice = 'all'

function showCandidates(key) {
  if (destination !== key) {
    selectedFlyers.clear()
    flyerChoice = 'all'
  }
  destination = key
  const list = $('#candidates')
  const candidates = state.team
  const factor = Number($('#flightMultiplier').value)
  const flightRoute = d => {
    const r = d.routes.find(x=>x.key===key)
    return {...r, seconds:r.seconds*factor, damage:r.damage*factor, gold:r.gold*factor, max_gold:r.max_gold*factor}
  }
  const route = dragon.routes.find(r=>r.key===key)
  $('#dispatchName').textContent = route.name
  $('#dispatchBonus').textContent = 'Złoto '+multiplier(state.knowledge[key])+' · Podane nagrody zawierają wszystkie premie.'
  list.replaceChildren()
  const available = candidates.filter(d=>!d.ready && d.hp>=flightRoute(d).damage)
  if (!dispatching) {
    selectedFlyers.clear()
    available.filter(d=>flyerChoice==='all' || d.id===flyerChoice).forEach(d=>selectedFlyers.add(d.id))
  }
  const choose = (value) => {
    flyerChoice = value
    showCandidates(key)
    const options = [...list.querySelectorAll('button')]
    options.find(button=>button.getAttribute('aria-pressed')==='true')?.focus()
  }
  const all = document.createElement('button')
  all.type = 'button'
  all.textContent = 'Wszystkie ('+available.length+')'
  all.disabled = dispatching || !available.length
  all.setAttribute('aria-pressed', String(flyerChoice==='all'))
  all.onclick = () => choose('all')
  list.append(all)
  for (const d of candidates) {
    const r = flightRoute(d)
    const option = document.createElement('button')
    option.type = 'button'
    option.disabled = dispatching || !!d.ready || d.hp<r.damage
    option.append(portrait(d), document.createTextNode(d.name+(d.ready?' · Zajęty':d.hp<r.damage?' · Za mało HP':'')))
    option.setAttribute('aria-pressed', String(flyerChoice===d.id))
    const details = document.createElement('small')
    details.textContent = d.hp+'/'+d.max_hp+' HP · '+earnings(r)+' · '+travel(r)
    option.append(details)
    option.onclick = () => choose(d.id)
    list.append(option)
  }
  updateDispatch()
  if (!$('#dispatch').open && !dispatching) {
    $('#dispatch').showModal()
    $('#dispatch').scrollTop = 0
  }
}

function updateDispatch() {
  $('#flightMultiplier').disabled = dispatching
  $('#sendSelected').disabled = dispatching || !selectedFlyers.size
  $('#sendSelected').textContent = dispatching ? 'Wysyłanie…' : 'Wyślij wybrane ('+selectedFlyers.size+')'
}

$('#flightMultiplier').onchange = () => showCandidates(destination)

$('#sendSelected').onclick = async () => {
  if (dispatching || busy) return
  const ids = [...selectedFlyers]
  const key = destination
  const multiplier = Number($('#flightMultiplier').value)
  dispatching = true
  showCandidates(key)
  try {
    for (const id of ids) {
      await sync({action:'fly',key,id,multiplier})
      if (state.team.find(d=>d.id===id)?.destination !== key) break
      selectedFlyers.delete(id)
    }
  } finally {
    dispatching = false
    if (selectedFlyers.size) showCandidates(key)
    else $('#dispatch').close()
  }
}

function flightTimers() {
  for (const button of document.querySelectorAll('#flights button')) {
    const left = Math.max(0,Math.ceil(Number(button.dataset.ready)-time()))
    const label = left ? 'Powrót za '+duration(left) : 'Odbierz łupy'
    if (button.textContent!==label) button.textContent=label
    button.disabled = left>0
  }
}

const lootTooltip = document.createElement('div')
lootTooltip.className = 'lootTooltip'
lootTooltip.id = 'lootTooltip'
lootTooltip.setAttribute('role', 'tooltip')
lootTooltip.hidden = true
document.body.append(lootTooltip)

function positionLootTooltip(x, y) {
  lootTooltip.style.left = Math.max(8, Math.min(x + 14, innerWidth - lootTooltip.offsetWidth - 8))+'px'
  lootTooltip.style.top = Math.max(8, Math.min(y + 18, innerHeight - lootTooltip.offsetHeight - 8))+'px'
}

function expeditions() {
  lootTooltip.hidden = true
  $('#knowledgeNote').textContent = 'Każdy odbiór łupów zwiększa poznanie regionu o '+state.knowledge_step+
    ' p.p. dla wszystkich Twoich smoków. Przy 100% zdobywasz dwa razy więcej złota. Premia liczy się od chwili wylotu.'
  $('#flights').replaceChildren(...state.active.filter(d=>d.destination).sort((a,b)=>a.ready-b.ready).map(d=>{
    const row = document.createElement('section')
    const r = d.routes.find(x=>x.key===d.destination)
    row.innerHTML='<div><b></b><em></em></div><button></button>'
    row.querySelector('b').textContent = d.name+' #'+d.id
    row.querySelector('em').textContent = r.name
    const button = row.querySelector('button')
    button.dataset.ready=d.ready
    button.onclick=()=>sync({action:'collect',id:d.id})
    return row
  }))
  const flyers = state.team
  $('#itineraries').replaceChildren(...Object.entries(regions).map(([key,description])=>{
    const knowledge = state.knowledge[key]
    const routes = flyers.map(d=>d.routes.find(r=>r.key===key))
    const r = dragon.routes.find(x=>x.key===key)
    const card = document.createElement('article')
    card.innerHTML='<img alt=""><div><div class="regionTitle"><h2></h2><b></b></div><p></p>'+
      '<label>Poznanie regionu <span></span></label><progress max="100"></progress>'+
      '<div class="regionFooter"><div><b></b><em></em></div><button>Wybierz smoki</button></div></div>'
    card.querySelector('img').src='/static/places/'+({skory:'las',zelazo:'gory',srebro:'gory'}[key] || key)+'.svg'
    card.querySelector('h2').textContent = r.name
    card.querySelector('.regionTitle b').textContent = multiplier(knowledge)+' złota'
    card.querySelector('p').textContent = description
    card.querySelector('label span').textContent=knowledge+'%'
    const bar=card.querySelector('progress')
    bar.value=knowledge
    bar.setAttribute('aria-label','Poznanie regionu '+r.name)
    const loot = document.createElement('button')
    loot.type = 'button'
    loot.className = 'lootInfo'
    loot.textContent = 'i'
    loot.setAttribute('aria-label', 'Możliwe łupy — '+r.name)
    loot.setAttribute('aria-describedby', 'lootTooltip')
    const showLoot = (x, y) => {
      lootTooltip.textContent = r.items.join(' · ')+' · Złoto · Sława. Przedmioty nie są gwarantowane.'
      lootTooltip.hidden = false
      positionLootTooltip(x, y)
    }
    loot.onmouseenter = event => showLoot(event.clientX, event.clientY)
    loot.onmousemove = event => positionLootTooltip(event.clientX, event.clientY)
    loot.onmouseleave = () => { lootTooltip.hidden = true }
    loot.onfocus = () => {
      const rect = loot.getBoundingClientRect()
      showLoot(rect.right, rect.bottom)
    }
    loot.onblur = () => { lootTooltip.hidden = true }
    loot.onkeydown = event => { if (event.key === 'Escape') lootTooltip.hidden = true }
    card.querySelector('.regionTitle').append(loot)
    const footer=card.querySelector('.regionFooter')
    footer.querySelector('b').textContent = routes.length
      ? Math.min(...routes.map(x=>x.gold))+'–'+Math.max(...routes.map(x=>x.max_gold))+' złota · '+r.items.join(', ')
      : r.items.join(', ')
    const times=routes.length ? routes.map(x=>x.seconds) : [r.seconds]
    const slowest=Math.max(...times), fastest=Math.min(...times)
    footer.querySelector('em').textContent = duration(fastest)+(slowest===fastest?'':'–'+duration(slowest))+
      ' · '+(r.fame_max===1?'1':'1–'+r.fame_max)+' ★ · '+r.element
    const button=footer.querySelector('button')
    if (!flyers.length) {
      button.textContent='Ustal skład drużyny'
      button.onclick=()=>{ location.hash='gniazdo/druzyna' }
    } else button.onclick=()=>showCandidates(key)
    return card
  }))
  if ($('#dispatch').open) showCandidates(destination)
}
