const $ = selector => document.querySelector(selector)
const numberPL = value => value.toLocaleString('pl-PL',{maximumFractionDigits:2})

function qualityBadge(tier) {
  const q = state.genetics.tiers[tier]
  const badge = document.createElement('span')
  badge.className = 'quality'
  badge.style.setProperty('--quality',q.color)
  badge.textContent = 'T'+tier+' · '+q.name+' · +'+q.bonus+'%'
  badge.title = 'Premia do bazowych statystyk wypraw i walki'
  return badge
}

function markCard(node,d) {
  node.style.setProperty('--quality',state.genetics.tiers[d.tier].color)
  node.classList.add('tierCard')
}

function geneList(d,descriptions=false) {
  const list = document.createElement('span')
  list.className = 'genes'
  for (const perk of d.perks) {
    const line = document.createElement('span')
    line.textContent = perk.icon+' '+perk.name
    line.title = perk.description
    line.setAttribute('aria-label',line.textContent+'. '+perk.description)
    if (descriptions) {
      const description = document.createElement('span')
      description.textContent = perk.description
      line.append(description)
    }
    list.append(line)
  }
  if (d.perks.length<3) list.append('◇ Ukryte: '+(3-d.perks.length))
  return list
}

function showPair() {
  const form = $('#breed')
  const pair = ['mother','father'].map(field=>{
    const d = state.dragons.find(x=>x.id===Number(form.elements[field].value))
    const panel = $('#'+field+'Card')
    panel.replaceChildren()
    panel.hidden = !d
    if (d) {
      markCard(panel,d)
      const title = document.createElement('b')
      title.textContent = d.name+' #'+d.id+' · '+d.element
      panel.append(portrait(d),title,qualityBadge(d.tier),geneList(d,true))
    }
    return d
  })
  const valid = pair.every(Boolean)
  $('#availability').textContent = valid?'':'Potrzebujesz wolnej dorosłej samicy i wolnego dorosłego samca.'
  $('#prediction').hidden = !valid
  $('#createEgg').disabled = !valid || state.dragons.length >= state.capacity
  if (!valid) return
  const [mother,father] = pair
  const odds = state.genetics.odds[mother.tier+father.tier]
  $('#tierOdds').replaceChildren(...Object.entries(odds).map(([tier,chance])=>{
    const row = document.createElement('div')
    const value = document.createElement('b')
    value.textContent = chance+'%'
    row.append(qualityBadge(tier),value)
    return row
  }))
  const mutation = state.genetics.mutation
  $('#inheritance').textContent = 'Pierwszy perk pochodzi od matki, drugi od ojca. Trzeci ma '+(100-mutation)+'% szans na dziedziczenie i '+mutation+'% na mutację spoza zestawu rodziców. Wszystkie trzy są różne.'
}

function family() {
  const form = $('#breed')
  const adults = state.dragons.filter(x=>x.stage===3 && !x.ready && !x.listed)
  for (const [field,sex] of [['mother','F'],['father','M']]) {
    const select = form.elements[field]
    const previous = select.value
    const options = adults.filter(x=>x.sex===sex).map(x=>
      new Option(x.name+' #'+x.id+' · T'+x.tier+' · '+x.element,x.id,false,String(x.id)===previous))
    select.replaceChildren(...(options.length ? options : [new Option('Brak wolnego smoka','')]))
    select.onchange=showPair
  }
  showPair()
}

$('#breed').onsubmit = e => {
  e.preventDefault()
  sync({action:'breed',breeding_id:e.target.dataset.attempt,...Object.fromEntries(new FormData(e.target))})
}
