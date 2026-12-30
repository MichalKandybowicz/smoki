const regions = {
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

function showCandidates(key) {
  destination = key
  const list = $('#candidates')
  const candidates = state.team
  const route = dragon.routes.find(r=>r.key===key)
  $('#dispatchName').textContent = route.name
  $('#dispatchBonus').textContent = 'Złoto '+multiplier(state.knowledge[key])+' · Podane nagrody zawierają wszystkie premie.'
  list.replaceChildren()
  if (!candidates.length) list.textContent = 'Dodaj wyklutego smoka do drużyny.'
  for (const d of candidates) {
    const r = d.routes.find(x=>x.key===key)
    const row = document.createElement('div')
    row.innerHTML='<div><b></b><em></em><span></span><em></em></div><button></button>'
    markCard(row,d)
    row.prepend(portrait(d))
    row.querySelector("div").append(qualityBadge(d.tier))
    row.querySelector('b').textContent = d.name+' #'+d.id
    row.querySelector('em').textContent = d.element+' · '+d.hp+'/'+d.max_hp+' HP'+(d.element===r.element?' · Zgodny żywioł':'')
    row.querySelector('span').textContent = earnings(r)+' · '+travel(r)
    row.querySelectorAll('em')[1].textContent = r.item+' · '+numberPL(d.luck*5)+'% na miejsce · Miejsca: '+d.stage
    const button = row.querySelector('button')
    button.disabled = !!d.ready || d.hp<r.damage
    button.textContent = d.ready ? 'Zajęty' : d.hp<r.damage ? 'Za mało HP' : 'Wyślij'
    button.onclick = () => sync({action:'fly',key,id:d.id})
    list.append(row)
  }
  if (!$('#dispatch').open) {
    $('#dispatch').showModal()
    $('#dispatch').scrollTop = 0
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

function expeditions() {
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
      '<div class="regionFooter"><div><b></b><em></em></div><button>Wybierz smoka</button></div></div>'
    card.querySelector('img').src='/static/places/'+key+'.svg'
    card.querySelector('h2').textContent = r.name
    card.querySelector('.regionTitle b').textContent = multiplier(knowledge)+' złota'
    card.querySelector('p').textContent = description
    card.querySelector('label span').textContent=knowledge+'%'
    const bar=card.querySelector('progress')
    bar.value=knowledge
    bar.setAttribute('aria-label','Poznanie regionu '+r.name)
    const footer=card.querySelector('.regionFooter')
    footer.querySelector('b').textContent = routes.length
      ? Math.min(...routes.map(x=>x.gold))+'–'+Math.max(...routes.map(x=>x.max_gold))+' złota · '+r.item
      : r.item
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
