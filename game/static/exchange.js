let nestTab = 'Smoki', auctionTab = 'Aktywne aukcje'
let marketDetailItem = null
function control(label, handle, disabled=false) {
  const b = document.createElement('button')
  b.type = 'button'
  b.textContent = label
  b.onclick = handle
  b.disabled = disabled
  return b
}
function tabs(selector, labels, selected, change) {
  $(selector).replaceChildren(...labels.map(label=>{
    const button = control(label, ()=>change(label))
    button.setAttribute('aria-pressed',label===selected)
    return button
  }))
}
const nestRoutes = {Smoki:'', Jaja:'jaja', Rozmnażanie:'rozmnazanie', Magazyn:'magazyn'}
function renderNest() {
  tabs('#nestTabs',Object.keys(nestRoutes),nestTab,label=>{ location.hash='gniazdo'+(nestRoutes[label]?'/'+nestRoutes[label]:'') })
  const panel = $('#nestList')
  panel.replaceChildren()
  panel.hidden = !['Smoki','Jaja'].includes(nestTab)
  $('#nestRules').hidden = nestTab!=='Rozmnażanie'
  $('#starter').hidden = nestTab!=='Smoki' || state.dragons.some(d=>d.stage) || !state.dragons.some(d=>!d.stage)
  $('#breedingPanel').hidden = nestTab!=='Rozmnażanie'
  $('#itemsPanel').hidden = nestTab!=='Magazyn'
  $('#eggsPanel').hidden = nestTab!=='Jaja'
  if (nestTab==='Rozmnażanie') {
    $('#breed').dataset.attempt ||= state.breeding_id
    return
  }
  if (nestTab==='Magazyn') return
  const eggs = nestTab==='Jaja'
  if (eggs) {
    const heading = document.createElement('h3')
    heading.textContent = 'Opiekun jaj'
    panel.append(heading,control('Kup losowe jajo T1 · '+state.price+' ◉',()=>{
      $('#egg').reset()
      $('#egg').closest('dialog').showModal()
    },state.gold<state.price || state.dragons.length>=state.capacity))
    return
  }
  const members = state.dragons.filter(d=>d.stage && d.team && !d.listed)
  const others = state.dragons.filter(d=>d.stage && !members.includes(d))
  const heading = document.createElement('h2')
  heading.textContent = 'Drużyna · '+members.length+' / 6'
  const slots = document.createElement('div')
  slots.className = 'nestCards'
  for (let i=0; i<6; i++) {
    if (members[i]) slots.append(dragonCard(members[i],members.length))
    else {
      const empty = document.createElement('div')
      empty.className = 'emptyTeamSlot'
      empty.textContent = 'Wolne miejsce'
      empty.setAttribute('aria-label','Miejsce '+(i+1)+' w drużynie jest wolne')
      slots.append(empty)
    }
  }
  const otherHeading = document.createElement('h2')
  otherHeading.textContent = 'Smoki poza drużyną'
  const reserve = document.createElement('div')
  reserve.className = 'nestCards'
  reserve.append(...others.map(d=>dragonCard(d,members.length)))
  if (!others.length) reserve.textContent = members.length ? 'Wszystkie wyklute smoki są w drużynie.' : 'Nie masz jeszcze wyklutych smoków. Inkubację rozpoczniesz w zakładce Jaja.'
  const hint = document.createElement('p')
  hint.textContent = members.length===6
    ? 'Drużyna jest pełna. Usuń z niej smoka, aby zrobić miejsce dla kolejnego.'
    : 'Dodaj smoki z listy poniżej. Drużyna może wyruszać na wyprawy i walczyć na arenie.'
  panel.append(heading,hint,slots,otherHeading,reserve)
}

function dragonCard(d, count) {
  const card = document.createElement('article')
  card.className = 'nestDragonCard'
  markCard(card,d)
  const open = control('',()=>selectDragon(d))
  open.className = 'dragonCardProfile'
  open.setAttribute('aria-label','Otwórz profil smoka '+d.name)
  const name = document.createElement('strong')
  name.textContent = (d.sex==='F'?'♀ ':'♂ ')+d.name
  const info = document.createElement('span')
  info.textContent = d.element+' · '+d.age
  open.append(portrait(d),name,info)
  const health = document.createElement('progress')
  health.max = d.max_hp
  health.value = d.hp
  health.setAttribute('aria-label','Zdrowie '+d.name)
  const hp = document.createElement('span')
  hp.textContent = 'HP '+d.hp+' / '+d.max_hp+' · '+d.fame+' ★'
  const quality = state.genetics.tiers[d.tier]
  card.title = 'T'+d.tier+' · '+quality.name
  const stats = statTotals(d)
  const status = document.createElement('small')
  status.dataset.dragonStatus = d.id
  status.textContent = d.listed ? 'Na giełdzie' : rosterStatus(d,time())
  card.append(open,hp,health,stats,status)
  if (!d.listed) {
    const busy = d.team && (!!d.destination || d.resting)
    const button = control(d.team?'Usuń z drużyny':'Dodaj do drużyny',
      ()=>sync({action:d.team?'leave':'join',id:d.id}),busy || (!d.team && count>=6))
    if (busy) button.title = 'Zakończ wyprawę lub odpoczynek przed zmianą składu.'
    card.append(button)
  }
  return card
}
function marketTab(exchange) {
  $('#goods').hidden=exchange
  $('#exchange').hidden=!exchange
  $('#goodsTab').setAttribute('aria-pressed',!exchange)
  $('#exchangeTab').setAttribute('aria-pressed',exchange)
  if (exchange) sync()
}
$('#goodsTab').onclick = ()=>marketTab(false)
$('#exchangeTab').onclick = ()=>marketTab(true)
$('#marketBack').onclick = ()=>{ location.hash='dolina' }
$('#listing').onsubmit = e=>{
  e.preventDefault()
  sync({action:'list',...Object.fromEntries(new FormData(e.target))})
}
function renderExchange() {
  renderItemExchange()
  const form = $('#listing')
  const available = state.dragons.filter(d=>!d.ready && !d.listed)
  const select = form.elements.id
  const previous = select.value
  select.replaceChildren(...available.map(d=>new Option(d.name+' · '+d.age+' · T'+d.tier,d.id,false,String(d.id)===previous)))
  form.querySelector('button').disabled = !available.length || state.gold<state.auction_fee
  $('#terms').textContent = 'Bezzwrotna opłata '+state.auction_fee+' ◉ · '+state.auction_hours+' h · prowizja '+state.commission+'% · Oferta w ostatnich '+state.extension_window+' min ustawia czas do końca na '+state.extension_minutes+' min.'
  const filters = {'Aktywne aukcje':'active','Moje aukcje':'mine','Moje licytacje':'bid','Do odebrania':'reward'}
  tabs('#auctionTabs',Object.keys(filters),auctionTab,label=>{ auctionTab=label; renderExchange() })
  const rows = $('#auctionRows')
  const drafts = new Map([...rows.querySelectorAll('input')].map(i=>[i.name,i.value]))
  rows.replaceChildren()
  const value = name=>$('#auctionFilters [name="'+name+'"]').value
  const matching = state.auctions.filter(a=>
    (auctionTab==='Do odebrania'?a.claim||a.payout:a[filters[auctionTab]]) &&
    a.name.toLocaleLowerCase('pl').includes(value('search').trim().toLocaleLowerCase('pl')) &&
    (!value('kind') || a.egg===(value('kind')==='egg')) &&
    (!value('tier') || a.tier===Number(value('tier'))) &&
    (!value('element') || a.element===value('element')) &&
    (!value('sex') || a.sex===value('sex')) &&
    (!value('max') || a.price<=Number(value('max'))))
  matching.sort((a,b)=>value('sort')==='price'?a.price-b.price:value('sort')==='tier'?b.tier-a.tier:Date.parse(a.ends)-Date.parse(b.ends))
  $('#auctionCount').textContent = 'Oferty · '+matching.length
  for (const a of matching) {
    const row = document.createElement('article')
    row.className = 'auctionCard'
    markCard(row,a)
    const art = document.createElement('div')
    art.className = 'auctionArt'
    if (a.egg) {
      const icon = document.createElementNS('http://www.w3.org/2000/svg','svg')
      icon.setAttribute('viewBox','185 95 230 230')
      icon.setAttribute('aria-hidden','true')
      const egg = $('#eggIcon').cloneNode(true)
      egg.removeAttribute('id')
      icon.append(egg)
      icon.style.filter = hue(a)
      art.append(icon)
    } else art.append(portrait(a))
    const heading = document.createElement('h3')
    heading.textContent = a.name+' · '+(a.egg?'Jajo':'Smok')+' · '+a.price+' ◉'
    const meta = document.createElement('p')
    meta.textContent = (a.sex==='F'?'♀ ':'♂ ')+a.element+' · '+a.age+' · T'+a.tier
    const stats = document.createElement('p')
    stats.textContent = 'Wyprawy '+numberPL(a.expedition_total)+' · Walka '+numberPL(a.combat_total)+' · '+a.fame+' ★'
    const timer = document.createElement('time')
    timer.dateTime = a.ends
    timer.dataset.auctionEnd = a.ends
    timer.title = new Date(a.ends).toLocaleString('pl-PL')
    const actions = document.createElement('div')
    actions.className = 'auctionActions'
    const details = document.createElement('div')
    details.className = 'auctionDetails'
    const perks = document.createElement('p')
    perks.textContent = a.perks.map(p=>p.name).join(' · ') || 'Perki ukryte'
    details.append(heading,meta,stats,perks,timer)
    row.append(art,details,actions)
    if (a.can_bid) {
      const field = document.createElement('input')
      field.type='number'
      field.name=String(a.id)
      field.min=a.minimum
      field.placeholder='Od '+a.minimum+' złota'
      field.setAttribute('aria-label','Kwota oferty')
      field.value=drafts.get(field.name)||''
      actions.append(field,control('Licytuj',()=>{
        if (field.value && field.reportValidity()) sync({action:'bid',auction:a.id,price:field.value})
        else field.focus()
      }),control('Podbij do '+a.minimum+' ◉',()=>sync({action:'bid',auction:a.id,price:a.minimum})))
    }
    for (const [action,label] of [['claim','Odbierz '+(a.egg?'jajo':'smoka')],['payout','Odbierz złoto']])
      if (a[action]) actions.append(control(label,()=>sync({action,auction:a.id})))
    rows.append(row)
  }
  if (!rows.childElementCount) rows.textContent='Brak aukcji pasujących do filtrów.'
  auctionTimers()
}

$('#auctionFilters').oninput = ()=>renderExchange()
$('#resetAuctionFilters').onclick = ()=>{
  for (const input of $('#auctionFilters').querySelectorAll('input,select'))
    input.value=input.name==='sort'?'ends':''
  renderExchange()
}
function auctionTimers() {
  document.querySelectorAll('[data-auction-end]').forEach(label=>{
    const left = Math.max(0,Math.ceil(Date.parse(label.dataset.auctionEnd)/1000-time()))
    label.textContent = left ? 'Do końca '+Math.floor(left/3600)+' h '+Math.floor(left%3600/60)+' min '+left%60+' s' : 'Aukcja zakończona'
    label.classList.toggle('endingSoon',left>0 && left<state.extension_window*60)
  })
}
$('#itemListing').onsubmit = e=>{
  e.preventDefault()
  sync({action:'item_list',...Object.fromEntries(new FormData(e.target))})
}
function renderItemExchange() {
  const list = $('#itemOrders')
  list.replaceChildren()
  for (const item of Object.keys(state.market)) {
    const market = state.item_market[item]
    const card = document.createElement('article')
    card.className = 'itemCard'
    const icon = itemIcon(item,'itemGem')
    const title = document.createElement('h3')
    title.textContent = item
    const inventory = document.createElement('span')
    inventory.className = 'itemInventory'
    inventory.textContent = 'W magazynie · '+numberPL(state.inventory[item]||0)
    const prices = document.createElement('div')
    prices.className = 'itemCardPrices'
    prices.append(priceSummary('Najniższa sprzedaż',market.best_sell,market.sell_count),
      priceSummary('Najlepszy skup',market.best_buy,market.buy_count))
    const more = control('Więcej · rynek i historia →',()=>openItemDetails(item))
    more.className = 'ghost itemMore'
    card.append(icon,title,inventory,prices,more)
    list.append(card)
  }
  if ($('#itemDetails').open && marketDetailItem) renderItemDetails()
}

function priceSummary(label,price,count) {
  const row = document.createElement('div')
  const caption = document.createElement('span')
  caption.textContent = label
  const value = document.createElement('strong')
  value.textContent = price===null ? 'Brak ofert' : numberPL(price)+' ◉ / szt.'
  const amount = document.createElement('small')
  amount.textContent = offerCount(count)
  row.append(caption,value,amount)
  return row
}

function quantitySummary(label,orders,side) {
  const row = document.createElement('div')
  const caption = document.createElement('span')
  caption.textContent = label
  const value = document.createElement('strong')
  const quantity = orders.filter(order=>order.side===side)
    .reduce((total,order)=>total+order.remaining,0)
  value.textContent = numberPL(quantity)+' szt.'
  row.append(caption,value)
  return row
}

function offerCount(count) {
  const mod100 = count%100, mod10 = count%10
  const noun = count===1 ? 'oferta' : mod10>=2 && mod10<=4 && !(mod100>=12 && mod100<=14) ? 'oferty' : 'ofert'
  return numberPL(count)+' '+noun
}

function openItemDetails(item) {
  marketDetailItem = item
  const form = $('#itemListing')
  form.reset()
  form.elements.namedItem('item').value = item
  renderItemDetails()
  $('#itemDetails').showModal()
}

function renderItemDetails() {
  const item = marketDetailItem
  if (!item || !state.item_market[item]) return
  const drafts = new Map([...$('#itemOffers').querySelectorAll('input[data-order]')]
    .map(field=>[field.dataset.order,field.value]))
  const market = state.item_market[item]
  $('#itemDetailArtwork').replaceChildren(itemIcon(item,'itemDetailIcon'))
  $('#itemDetailName').textContent = item
  $('#itemDetailInventory').textContent = 'W magazynie · '+numberPL(state.inventory[item]||0)+' szt.'
  const active = state.item_orders.filter(order=>order.item===item && order.active)
  $('#itemDetailSummary').replaceChildren(
    quantitySummary('Łącznie na sprzedaż',active,'sell'),
    quantitySummary('Łączne zapotrzebowanie na zakup',active,'buy'))
  const sells = active.filter(order=>order.side==='sell' && !order.mine)
    .sort((a,b)=>a.price-b.price || a.id-b.id)
  const buys = active.filter(order=>order.side==='buy' && !order.mine)
    .sort((a,b)=>b.price-a.price || a.id-b.id)
  const own = state.item_orders.filter(order=>order.item===item && order.mine)
  $('#itemOffers').replaceChildren(orderGroup('Najtańsze oferty sprzedaży',sells,'sell'),
    orderGroup('Najlepsze oferty kupna',buys,'buy'),orderGroup('Twoje oferty',own,'mine',drafts))
  renderItemHistory(market.history)
  $('#itemListing').elements.namedItem('item').value = item
}

function orderGroup(title,orders,side,drafts=new Map()) {
  const group = document.createElement('section')
  group.className = 'quoteGroup'
  const heading = document.createElement('h3')
  heading.textContent = title
  group.append(heading)
  const shown = side==='mine' ? orders : orders.slice(0,3)
  if (!shown.length) {
    const empty = document.createElement('p')
    empty.textContent = side==='mine' ? 'Nie masz jeszcze ofert dla tego przedmiotu.' : 'Brak aktywnych ofert.'
    group.append(empty)
  }
  shown.forEach((order,index)=>{
    const row = document.createElement('div')
    row.className = 'quoteRow'
    const price = document.createElement('strong')
    price.textContent = numberPL(order.price)+' ◉ / szt.'
    const amount = document.createElement('span')
    amount.textContent = numberPL(order.remaining)+' szt.'
    row.append(price,amount)
    if (side==='sell' && index===0) {
      const quantity = quantityInput(order,'Kupowana ilość',drafts)
      const buy = control('Kup najtaniej',()=>{
        if (quantity.value && quantity.reportValidity())
          sync({action:'item_buy',item:order.item,order:order.id,quantity:quantity.value})
      },state.gold<order.price)
      buy.className = 'quoteAction'
      row.append(quantity,buy)
    } else if (side==='buy' && index===0) {
      const quantity = quantityInput(order,'Sprzedawana ilość',drafts)
      quantity.max = Math.min(order.remaining,state.inventory[order.item]||0)
      const sell = control('Sprzedaj',()=>{
        if (quantity.value && quantity.reportValidity())
          sync({action:'item_fill',order:order.id,quantity:quantity.value})
      },!Number(quantity.max))
      sell.className = 'quoteAction'
      row.append(quantity,sell)
    }
    if (side==='mine' && order.active)
      row.append(control('Anuluj pozostałą ofertę',()=>sync({action:'item_cancel',order:order.id})))
    if (side==='mine' && !order.active) {
      const closed = document.createElement('small')
      closed.textContent = 'Oferta zamknięta'
      row.append(closed)
    }
    group.append(row)
  })
  return group
}

function quantityInput(order,label,drafts) {
  const field = document.createElement('input')
  field.type = 'number'
  field.min = 1
  field.max = order.remaining
  field.value = drafts.get(String(order.id)) || '1'
  field.dataset.order = order.id
  field.required = true
  field.setAttribute('aria-label',label)
  return field
}

function renderItemHistory(history) {
  const chart = $('#itemHistory')
  chart.replaceChildren()
  const populated = history.map(day=>day.average).filter(value=>value!==null)
  const ceiling = Math.max(1,...populated)
  const formatter = new Intl.DateTimeFormat('pl-PL',{day:'numeric',month:'short'})
  for (const day of history) {
    const column = document.createElement('div')
    column.className = 'historyDay'
    const value = document.createElement('strong')
    value.textContent = day.average===null ? '—' : numberPL(day.average)+' ◉'
    const bar = document.createElement('span')
    bar.className = 'historyBar'
    bar.style.height = day.average===null ? '3px' : Math.max(6,day.average/ceiling*100)+'%'
    const date = document.createElement('time')
    date.dateTime = day.date
    date.textContent = formatter.format(new Date(day.date+'T12:00:00'))
    date.title = day.quantity ? numberPL(day.quantity)+' szt. w transakcjach' : 'Brak transakcji'
    column.append(value,bar,date)
    chart.append(column)
  }
}

function statTotals(d, baseOnly=false) {
  const expeditionTotal = ['strength','speed','luck','defense','stamina']
    .reduce((sum,key)=>sum+d[key],0)
  const combatTotal = Object.values(d.combat).reduce((sum,value)=>sum+value,0)
  const stats = document.createElement('table')
  stats.className = 'cardTotals'
  stats.title = baseOnly ? 'Suma bazowych statystyk bez bonusów. Suma walki obejmuje HP i wartości procentowe.' : 'Wyprawy uwzględniają tier, wiek i aktywne perki statystyk. Walka uwzględnia tier i trening. Suma walki obejmuje HP i wartości procentowe.'
  const head = document.createElement('thead')
  const labels = document.createElement('tr')
  for (const label of (baseOnly ? ['Suma','Baza'] : ['Suma','Baza','Z bonusami'])) {
    const cell = document.createElement('th')
    cell.scope = 'col'
    cell.textContent = label
    labels.append(cell)
  }
  head.append(labels)
  const body = document.createElement('tbody')
  const sum = values=>Object.values(values).reduce((total,value)=>total+value,0)
  for (const [label,base,total] of [
    ['Wyprawy',sum(d.base_attributes),expeditionTotal],
    ['Walka',sum(d.base_combat),combatTotal]
  ]) {
    const row = document.createElement('tr')
    const name = document.createElement('th')
    name.scope = 'row'
    name.textContent = label
    row.append(name)
    for (const value of (baseOnly ? [base] : [base,total])) {
      const cell = document.createElement('td')
      cell.textContent = numberPL(value)
      row.append(cell)
    }
    body.append(row)
  }
  stats.append(head,body)
  return stats
}
