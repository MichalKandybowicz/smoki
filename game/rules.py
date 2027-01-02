import random
from datetime import timedelta

from django.db.models import Count

from .equipment import ARMOR, SLOTS
from . import genetics
from .potions import POTIONS, REAGENTS, active_potions
from .arena import SKILLS, attack, combat_stats, rotation, train, training_cost, training_gain
from .models import Dragon, ExpeditionReport
from .notifications import record_ready, activity_key

STAGES = ['Jajo', 'Pisklę', 'Młody smok', 'Dorosły smok']
GROWTH = [20, 60, 120]
from django.conf import settings
from .exchange import space, slot_price

PRICE = settings.EGG_PRICE

MARKET = {'Ognisty pył': 50, 'Lodowa sól': 25, 'Leśny ekstrakt': 10, 'Żywica': 5, 'Bursztyn': 9, 'Kryształ': 15, 'Perła': 20, 'Obsydian': 30, 'Rubin': 40}

MARKET.update({'Skóra': 10, 'Bryłka żelaza': 20, 'Bryłka srebra': 30})

ROUTES = {
    'las': ('Szmaragdowy Las', 30, 12, 'Żywica', 'Las'),
    'rzeka': ('Srebrna Rzeka', 55, 26, 'Bursztyn', 'Lód'),
    'morze': ('Morze Mgieł', 120, 60, 'Perła', 'Las'),
    'wyspy': ('Wyspy Iskier', 240, 135, 'Rubin', 'Ogień'),
    'gory': ('Lodowe Szczyty', 90, 43, 'Kryształ', 'Lód'),
    'wulkan': ('Góra Popiołu', 180, 95, 'Obsydian', 'Ogień'),
}


ROUTES.update({
    'skory': ('Leśne ostępy', 30, 12, 'Skóra', 'Las'),
    'zelazo': ('Żelazna kopalnia', 90, 43, 'Bryłka żelaza', 'Lód'),
    'srebro': ('Srebrna kopalnia', 120, 60, 'Bryłka srebra', 'Ogień'),
})

ROUTE_ITEMS = {
    'las': ['Żywica', 'Skóra', 'Leśny ekstrakt'],
    'rzeka': ['Bursztyn', 'Skóra', 'Lodowa sól'],
    'gory': ['Kryształ', 'Bryłka żelaza', 'Lodowa sól'],
    'morze': ['Perła', 'Bursztyn', 'Lodowa sól'],
    'wulkan': ['Obsydian', 'Bryłka żelaza', 'Ognisty pył'],
    'wyspy': ['Rubin', 'Perła', 'Bryłka srebra', 'Ognisty pył'],
    'skory': ['Skóra', 'Żywica', 'Leśny ekstrakt'],
    'zelazo': ['Bryłka żelaza', 'Kryształ', 'Obsydian'],
    'srebro': ['Bryłka srebra', 'Bryłka żelaza', 'Rubin'],
}

def attributes(d):
    return {field: round(genetics.scaled(getattr(d, field), d.tier) + d.stage
                         + genetics.effect(d, field), 2)
            for field in genetics.GENES if field != 'element'}


RECIPES = {
    'heal': dict(name='Balsam leśny', items=['Żywica', 'Bursztyn'],
                 effect='Natychmiast przywraca pełne HP zranionemu smokowi.'),
    'growth': dict(name='Esencja wzrostu', items=['Kryształ', 'Perła'],
                   effect='Kończy oczekiwanie na wyklucie lub kolejny etap wzrostu.'),
    'charm': dict(name='Talizman bogactwa', items=['Obsydian', 'Rubin'],
                  effect='Dodaje 100 złota do nagrody za jeden lot.'),
}

RECIPES.update({key: dict(spec, effect='Wytwarza składnik mikstur do skarbca.')
                for key, spec in REAGENTS.items()})
RECIPES.update({key: dict(spec, effect=f"{spec['label']} +30% przez 24 godziny. Efekt nie kumuluje się.")
                for key, spec in POTIONS.items()})


RECIPES.update(ARMOR)

def recipe_block(d, key, now):
    if key in ARMOR:
        return ''
    if key == 'growth':
        if d.destination or d.resting or not d.ready or d.ready <= now:
            return 'Najpierw rozpocznij inkubację lub wzrost.'
    elif not d.stage or d.ready:
        return 'Wybierz wolnego, wyklutego smoka.'
    elif key == 'heal' and not d.wounds:
        return 'Smok ma pełne HP.'
    elif key in POTIONS and d.potions.get(key, 0) > now.timestamp():
        return 'Ta mikstura jest już aktywna. Poczekaj na wygaśnięcie efektu.'
    elif key == 'charm' and d.gold_charm:
        return 'Talizman jest już aktywny.'
    return ''


def craft(keeper, d, key, now):
    if key not in RECIPES:
        raise ValueError('Nieznana receptura.')
    recipe = RECIPES[key]
    if any(keeper.inventory.get(item, 0) < 1 for item in recipe['items']):
        raise ValueError('Brakuje składników.')
    for item in recipe['items']:
        keeper.inventory[item] -= 1
        if not keeper.inventory[item]:
            del keeper.inventory[item]
    name = recipe['name']
    keeper.inventory[name] = keeper.inventory.get(name, 0) + 1
    keeper.save()
    return None, f"Wytworzono: {name}. Przedmiot trafił do magazynu."


def use_item(keeper, d, key, now):
    if key not in {'heal', 'growth', 'charm'} | POTIONS.keys():
        raise ValueError('Nie można użyć tego przedmiotu.')
    blocked = recipe_block(d, key, now)
    if blocked:
        raise ValueError(blocked)
    name = RECIPES[key]['name']
    if keeper.inventory.get(name, 0) < 1:
        raise ValueError('Brak przedmiotu w magazynie.')
    keeper.inventory[name] -= 1
    if not keeper.inventory[name]:
        del keeper.inventory[name]
    if key == 'heal':
        d.wounds = 0
    elif key == 'growth':
        d.ready = now
    elif key in POTIONS:
        d.potions[key] = (now + timedelta(hours=24)).timestamp()
    else:
        d.gold_charm = True
    keeper.save()
    d.save()
    return d, f"{d.name} · {name}"


KNOWLEDGE_STEP = 5


def region_knowledge(keeper):
    counts = dict(ExpeditionReport.objects.filter(
        owner=keeper, collected__isnull=False
    ).order_by().values_list('location').annotate(total=Count('pk')))
    return {key: min(100, counts.get(name, 0) * KNOWLEDGE_STEP)
            for key, (name, *_) in ROUTES.items()}


def bonus_gold(amount, percent):
    return (amount * percent + 50) // 100


def route(d, key, bonus=0):
    name, seconds, gold, item, element = ROUTES[key]
    stats = attributes(d)
    flight = seconds * (1 - stats['speed'] / 50)
    flight *= 1 - genetics.effect(d, 'flight_discount') / 100
    reward = gold + 100 * d.gold_charm + int(stats['strength'] + 0.5) + genetics.effect(d, 'gold')
    damage = max(1, 4 + seconds // 7 - int(stats['defense'] + 0.5) - genetics.effect(d, 'protection'))
    if element == d.element:
        reward += (gold // 4) * genetics.effect(d, 'element_multiplier', 1)
    return dict(key=key, name=name, seconds=round(flight),
                gold=reward + bonus_gold(reward, bonus),
                max_gold=reward + 10 + bonus_gold(reward + 10, bonus),
                fame_max=1 + int(seconds >= 90) + int(seconds >= 180), damage=damage, item=item, items=ROUTE_ITEMS[key], element=element)


def archived_parent(parent):
    if parent and parent.released:
        return dict(id=parent.pk, name=parent.name, element=parent.element,
                    age=STAGES[parent.stage], **attributes(parent), quality=genetics.quality(parent.tier),
                    perks=[genetics.PERKS[k].name for k in genetics.visible(parent)])


def describe(d, now, knowledge):
    return dict(team=d.team, listed=d.listed, id=d.pk, name=d.name, sex=d.sex, mother=d.mother_id, father=d.father_id,
                former_parents=[archived_parent(p) for p in (d.mother, d.father) if p and p.released],
                element=d.element, tier=d.tier, created_at=d.created_at, stored=d.stage == 0 and d.ready is None,
                perks=[genetics.perk_info(k) for k in genetics.visible(d)],
                base_attributes={field: getattr(d, field) for field in genetics.GENES if field != 'element'},
                base_combat={key: spec[1] for key, spec in SKILLS.items()},
                **attributes(d), fame=d.fame, hp=d.hp, max_hp=d.max_hp,
                equipment=d.equipment, potions=active_potions(d, now), combat=combat_stats(d, now), levels=d.combat, combat_base={key: d.combat_base.get(key, spec[1]) for key, spec in SKILLS.items()},
                training_options={key: dict(cost=training_cost(d.combat.get(key, 0)), gain=training_gain(key, d.combat.get(key, 0))) for key in SKILLS}, opening=rotation(d)[0], next_attack=d.next_attack.timestamp() if d.next_attack else 0, gold_charm=d.gold_charm, blocked={key: recipe_block(d, key, now) for key in RECIPES},
                resting=d.resting, rest_seconds=d.rest_seconds,
                stage=d.stage, age=STAGES[d.stage], destination=d.destination,
                ready=d.ready.timestamp() if d.ready else None,
                routes=[route(d, key, knowledge[key]) for key in ROUTES])


HATCHERY_PRICES = (1000, 4000, 12000, 50000)


def play(keeper, data, now):
    owned = keeper.dragon_set.filter(released=False)
    action = data.get('action')
    if action == 'craft':
        return craft(keeper, None, data.get('key'), now)
    if action == 'expand_hatchery':
        index = keeper.hatchery_slots - 2
        if index >= len(HATCHERY_PRICES):
            raise ValueError('Wylęgarnia ma już sześć miejsc.')
        price = HATCHERY_PRICES[index]
        if keeper.gold < price:
            raise ValueError('Za mało złota na miejsce w wylęgarni.')
        keeper.gold -= price
        keeper.hatchery_slots += 1
        keeper.save()
        return None, 'Wykupiono miejsce w wylęgarni!'
    if action == 'expand':
        if keeper.gold < slot_price(keeper):
            raise ValueError('Za mało złota na nowe miejsce.')
        keeper.gold -= slot_price(keeper)
        keeper.capacity += 1
        keeper.save()
        return None, 'W dolinie jest miejsce na kolejnego smoka!'
    if action in ('buy', 'breed'):
        name = data.get('name', '').strip()
        if not 1 <= len(name) <= 24:
            raise ValueError('Podaj imię o długości do 24 znaków.')
        if action == 'breed':
            sequence = data.get('breeding_id')
            if not sequence or not sequence.isdecimal() or len(sequence) > 18:
                raise ValueError('Odśwież formularz hodowli.')
            sequence = int(sequence)
            if sequence != keeper.breeding_sequence:
                previous = keeper.dragon_set.filter(breeding_id=sequence, name=name,
                    mother_id=data.get('mother'), father_id=data.get('father')).first()
                if previous:
                    return previous, 'To jajo zostało już utworzone.'
                raise ValueError('Formularz został już użyty. Otwórz gniazdo ponownie.')
            space(keeper)
            adults = owned.filter(listed=False, stage=3, ready=None, destination='', resting=False)
            mother = adults.filter(pk=data.get('mother'), sex='F').first()
            father = adults.filter(pk=data.get('father'), sex='M').first()
            if not mother or not father:
                raise ValueError('Wybierz wolną dorosłą samicę i wolnego dorosłego samca.')
            child = Dragon.offspring(keeper, name, mother, father, sequence)
            keeper.breeding_sequence += 1
            keeper.save(update_fields=['breeding_sequence'])
            return child, 'Jajo pary trafiło do magazynu!'
        space(keeper)
        if keeper.gold < PRICE:
            raise ValueError('Podaj imię i sprawdź stan złota.')
        keeper.gold -= PRICE
        keeper.save()
        sexes = set(owned.values_list('sex', flat=True))
        sex = 'M' if sexes == {'F'} else 'F' if sexes == {'M'} else None
        return Dragon.egg(keeper, name, sex), 'Nowe jajo w magazynie!'

    d = owned.get(pk=data.get('id'), listed=False)
    if action in ('join', 'leave'):
        if not d.stage or (action == 'join' and not d.team and owned.filter(team=True).count() >= 6):
            raise ValueError('Drużyna mieści do sześciu wyklutych smoków.')
        if action == 'leave' and d.team and (d.destination or d.resting):
            raise ValueError('Zakończ wyprawę lub odpoczynek przed zmianą składu.')
        d.team = action == 'join'
        d.save(update_fields=['team'])
        return d, 'Zapisano skład drużyny.'
    if action == 'surrender':
        if d.stage or data.get('confirmed') != 'yes':
            raise ValueError('Potwierdź nieodwracalne oddanie jaja.')
        d.released = True
        d.save(update_fields=['released'])
        return None, 'Oddano jajo opiekunowi.'
    if not d.team and (action in ('fly', 'attack', 'train') or (action == 'rest' and not d.resting)):
        raise ValueError('Najpierw dodaj smoka do drużyny w gnieździe.')
    if action == 'attack':
        return attack(d, data.get('target'), now, data.get('opening'))
    if action == 'train':
        return train(d, keeper, data.get('skill'))
    if action == 'equip':
        slot, key = data.get('slot'), data.get('key', '')
        if slot not in SLOTS or (key and (key not in ARMOR or ARMOR[key]['slot'] != slot)):
            raise ValueError('Nieprawidłowy element zbroi.')
        if not d.stage or d.ready or d.destination or d.resting:
            raise ValueError('Wybierz wolnego, wyklutego smoka.')
        previous = d.equipment.get(slot)
        if previous == key or (not previous and not key):
            return d, 'Zbroja pozostaje bez zmian.'
        if key:
            name = ARMOR[key]['name']
            if keeper.inventory.get(name, 0) < 1:
                raise ValueError('Brak elementu zbroi w skarbcu.')
            keeper.inventory[name] -= 1
            if not keeper.inventory[name]:
                del keeper.inventory[name]
        if previous:
            name = ARMOR[previous]['name']
            keeper.inventory[name] = keeper.inventory.get(name, 0) + 1
        if key:
            d.equipment[slot] = key
        else:
            d.equipment.pop(slot, None)
        keeper.save()
        d.save()
        return d, 'Zapisano wyposażenie smoka.'
    if action == 'use_item':
        return use_item(keeper, d, data.get('key'), now)
    if action == 'release':
        if not d.stage or d.ready or d.destination or d.resting:
            raise ValueError('Możesz uwolnić tylko wyklutego smoka bez aktywnego zadania.')
        if not owned.exclude(pk=d.pk).exists():
            raise ValueError('Najpierw zdobądź kolejne jajo, aby móc kontynuować grę.')
        d.released = True
        d.save(update_fields=['released'])
        return None, f'{d.name} wraca na wolność. Zwolniono jedno miejsce.'
    if d.ready and now < d.ready:
        raise ValueError('Smok jest jeszcze zajęty.')
    # A player may collect before the first refresh after the timer expires.
    if d.ready:
        record_ready(keeper, [d], now)
        entry = keeper.notifications.filter(event_key=activity_key(d))
    if d.resting:
        if action != 'rest':
            raise ValueError('Najpierw zakończ odpoczynek.')
        d.wounds = 0
        d.resting = False
        d.ready = None
        message = 'Smok odzyskał pełnię zdrowia!'
    elif action == 'rest' and d.stage and d.wounds and not d.ready:
        d.resting = True
        d.ready = now + timedelta(seconds=d.rest_seconds)
        message = 'Smok odpoczywa w dolinie.'
    elif action == 'collect' and d.destination:
        r = route(d, d.destination)
        luck = attributes(d)['luck']
        # Older flights have no recorded departure time or HP cost.
        report, _ = ExpeditionReport.objects.get_or_create(
            dragon=d, collected=None,
            defaults=dict(owner=keeper, dragon_name=d.name, location=r['name'], returned=d.ready, item=r['item']),
        )
        rewards = [r['gold'] + random.randint(0, 10) for _ in range(report.multiplier)]
        gold = sum(rewards)
        count = sum(random.randrange(10000) < round(luck * 500)
                    for _ in range(d.stage * report.multiplier))
        report.collected = now
        report.bonus_gold = sum(bonus_gold(reward, report.bonus_percent) for reward in rewards)
        gold += report.bonus_gold
        report.gold = gold
        report.fame = sum(random.randint(1, r['fame_max']) for _ in range(report.multiplier))
        d.fame += report.fame
        loot = {}
        for _ in range(count):
            item = random.choice(r['items'])
            loot[item] = loot.get(item, 0) + 1
        report.loot = loot
        report.quantity = count
        report.save()
        d.gold_charm = False
        keeper.gold += gold
        for item, quantity in loot.items():
            keeper.inventory[item] = keeper.inventory.get(item, 0) + quantity
        keeper.save()
        loot_text = " · ".join(f"{item} × {quantity}" for item, quantity in loot.items()) or "Bez przedmiotów"
        message = f"+{gold} złota · +{report.fame} ★ · {loot_text}"
        knowledge = region_knowledge(keeper)[d.destination]
        message += f" · {r['name']} · poznanie {knowledge}%"
        entry.update(report=report, detail=f'{d.name} #{d.pk} · ' + message)
        d.destination = ''
        d.ready = None
    elif action == 'fly' and d.stage and not d.ready and data.get('key') in ROUTES:
        value = str(data.get('multiplier', '1'))
        if value not in {str(n) for n in range(1, 9)}:
            raise ValueError('Wybierz mnożnik wyprawy od ×1 do ×8.')
        multiplier = int(value)
        r = route(d, data['key'])
        r['damage'] *= multiplier
        r['seconds'] *= multiplier
        if d.hp < r['damage']:
            raise ValueError('Za mało HP. Pozwól smokowi odpocząć.')
        d.wounds += r['damage']
        d.destination = data['key']
        d.ready = now + timedelta(seconds=r['seconds'])
        ExpeditionReport.objects.create(
            owner=keeper, dragon=d, dragon_name=d.name, location=r['name'], item=r['item'],
            started=now, returned=d.ready, damage=r['damage'], multiplier=multiplier,
            bonus_percent=region_knowledge(keeper)[d.destination],
        )
        message = f"Wyprawa ×{multiplier} rozpoczęta · −{r['damage']} HP"
    elif action == 'grow' and not d.destination and d.stage < 3:
        if d.ready:
            d.stage += 1
            d.ready = None
            message = f'{d.name} · {STAGES[d.stage]}'
            entry.update(title='Wyklucie smoka' if d.stage == 1 else 'Nowy etap wzrostu',
                         detail=f'{d.name} #{d.pk} · {STAGES[d.stage]}')
        else:
            if d.stage == 0 and owned.filter(stage=0, ready__isnull=False).count() >= keeper.hatchery_slots:
                raise ValueError('Wylęgarnia jest pełna. Wykluj gotowe jajo lub wykup miejsce.')
            d.ready = now + timedelta(seconds=GROWTH[d.stage])
            message = 'Trwa inkubacja' if not d.stage else 'Smok rośnie'
    else:
        raise ValueError('Ta akcja jest teraz niedostępna.')
    d.save()
    return d, message
