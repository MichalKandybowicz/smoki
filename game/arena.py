import random
from datetime import timedelta

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.db.models import F, Q
from django.db.models.functions import Abs

from .models import Dragon, Duel
from .potions import active_potions
from .notifications import record_duel
from .genetics import scaled

def training_cost(level):
    return round((1 + level / 10) ** 3)


# Preview prices; the same formula applies beyond these ten levels.
TRAINING = [training_cost(level) for level in range(10)]
# Label, base value, gain per training, explanation
SKILLS = {
    'attack': ('Atak', 16, 2, 'Zwiększa obrażenia wszystkich trzech ciosów.'),
    'armor': ('Pancerz', 3, 1, 'Zmniejsza obrażenia przed krytykiem i blokiem.'),
    'initiative': ('Inicjatywa', 5, 1, 'Dodawana do rzutu 1–20 o pierwszy cios w rundzie.'),
    'critical': ('Krytyk', 10, 5, 'Szansa na podwójne obrażenia.'),
    'vitality': ('HP areny', 80, 10, 'Zdrowie na początku każdego pojedynku.'),
    'fire': ('Zionięcie ogniem', 2, 4, '125% ataku plus moc zionięcia, minus pancerz.'),
    'bite': ('Ugryzienie', 2, 4, 'Atak plus moc ugryzienia. Pomija połowę pancerza.'),
    'claws': ('Pazury', 2, 4, 'Atak plus moc pazurów. +15 p.p. do krytyka i o połowę mniejsza szansa rywala na unik.'),
    'block': ('Blok', 12, 3, 'Szansa na zmniejszenie obrażeń o połowę, także przy krytyku.'),
    'dodge': ('Unik', 6, 2, 'Szansa na uniknięcie całego ciosu. Po uniku kolejny cios zawsze trafia.'),
}
MOVES = ('fire', 'bite', 'claws')
PERCENT_STATS = ('critical', 'block', 'dodge')


# Higher-level HP keeps pace with damage. Slow down critical chance above level 3.
ADVANCED_GAINS = {'critical': 2, 'vitality': 25}


def gains(skill):
    base_gain = SKILLS[skill][2]
    return [base_gain if level < 3 else ADVANCED_GAINS.get(skill, base_gain)
            for level in range(len(TRAINING))]


TRAINING_GAINS = {key: gains(key) for key in SKILLS}


def roll_combat_base():
    result = {}
    for key, (_, base, _, _) in SKILLS.items():
        spread = max(1, round(base / 4))
        # Difference of uniform rolls gives a symmetric triangular distribution.
        result[key] = base + random.randrange(spread + 1) - random.randrange(spread + 1)
    return result



def training_gain(skill, level):
    return SKILLS[skill][2] if level < 3 else ADVANCED_GAINS.get(skill, SKILLS[skill][2])


def combat_stats(d, now=None):
    bonuses = {p["stat"] for p in active_potions(d, now)}
    stats = {key: round(scaled(d.combat_base.get(key, base), d.tier)
                       + min(d.combat.get(key, 0), 3) * gain
                       + max(0, d.combat.get(key, 0) - 3) * training_gain(key, 3), 2)
            for key, (_, base, gain, _) in SKILLS.items()}
    return {key: round(value * 1.3, 2) if key in bonuses else value for key, value in stats.items()}


def train(d, keeper, skill):
    if skill not in SKILLS or d.ready or not d.stage:
        raise ValueError('Wybierz wolnego smoka i rodzaj treningu.')
    level = d.combat.get(skill, 0)
    cost = training_cost(level)
    if keeper.gold < cost:
        raise ValueError('Brakuje złota na trening.')
    keeper.gold -= cost
    keeper.save(update_fields=['gold'])
    d.combat[skill] = level + 1
    d.save(update_fields=['combat'])
    return d, f'{d.name} · {SKILLS[skill][0]} · poziom {level+1} · −{cost} złota'


def fame_stake(winner_score, loser_score):
    # Elo with K=12 and a 100-point scale. Bound the exponent for large gaps.
    gap = max(-300, min(300, winner_score - loser_score))
    return max(1, min(11, round(12 / (1 + 10 ** (gap / 100)))))


def chance(percent):
    return random.randrange(10000) < round(percent * 100)


def strike(source, target, move, can_dodge):
    dodge = target['dodge'] * (0.5 if move == 'claws' else 1)
    if can_dodge and chance(dodge):
        return dict(move=move, damage=0, critical=False, dodged=True, blocked=False)

    power = source['attack'] * (1.25 if move == 'fire' else 1) + source[move]
    armor = target['armor'] * (0.5 if move == 'bite' else 1)
    critical = chance(source['critical'] + (15 if move == 'claws' else 0))
    blocked = chance(target['block'])
    damage = (power - armor) * (2 if critical else 1) * (0.5 if blocked else 1)
    return dict(move=move, damage=round(max(1, damage), 2), critical=critical,
                dodged=False, blocked=blocked)


def rotation(d, opening=None):
    # Ties use the displayed order. Training therefore guides offline defense too.
    first = opening or max(MOVES, key=lambda move: d.combat.get(move, 0))
    index = MOVES.index(first)
    return MOVES[index:] + MOVES[:index]


def simulate(a, b, opening=None, now=None):
    stats = [combat_stats(a, now), combat_stats(b, now)]
    moves = [rotation(a, opening), rotation(b)]
    hp = [s['vitality'] for s in stats]
    dodged = [False, False]
    rounds = []
    while min(hp) > 0:
        rolls = [s['initiative'] + random.randint(1, 20) for s in stats]
        first = random.randrange(2) if rolls[0] == rolls[1] else int(rolls[1] > rolls[0])
        hits = []
        for i in (first, 1-first):
            target = 1-i
            move = moves[i][len(rounds) % len(MOVES)]
            hit = strike(stats[i], stats[target], move, not dodged[target])
            dodged[target] = hit['dodged']
            hp[target] = max(0, round(hp[target] - hit['damage'], 2))
            hits.append(dict(attacker=(a,b)[i].pk, remaining=hp[target], **hit))
            if not hp[target]:
                break
        rounds.append(hits)
    return rounds, hp[0] > 0


def fight(a, b, opening=None, now=None):
    rounds, attacker_won = simulate(a, b, opening, now)
    winner, loser = (a,b) if attacker_won else (b,a)
    gain = fame_stake(winner.fame, loser.fame)
    loss = min(loser.fame, gain)
    winner.fame += gain
    loser.fame -= loss
    winner.save(update_fields=['fame'])
    loser.save(update_fields=['fame'])
    return Duel.objects.create(winning_keeper=winner.keeper, losing_keeper=loser.keeper, winner=winner, loser=loser, rounds=rounds, attacker_won=winner == a,
                               fame_gained=gain, fame_lost=loss)


def opponents(d):
    return (Dragon.objects.filter(team=True, stage__gt=0, released=False, listed=False)
            .exclude(keeper_id=d.keeper_id)
            .order_by(Abs(F('fame') - d.fame), 'pk')[:5])


def attack(d, target, now, opening=None):
    if opening is not None and opening not in MOVES:
        raise ValueError('Wybierz prawidłowy pierwszy cios.')
    if not d.stage or d.ready:
        raise ValueError('Do ataku potrzebujesz wolnego, wyklutego smoka.')
    if d.next_attack and d.next_attack > now:
        raise ValueError('Ten smok musi jeszcze poczekać na kolejny atak.')
    rival = next((r for r in opponents(d).select_for_update() if str(r.pk) == target), None)
    if rival is None:
        raise ValueError('Ten rywal nie jest już na liście. Wybierz innego.')
    duel = fight(d, rival, opening, now)
    record_duel(duel, d, rival)
    d.next_attack = now + timedelta(hours=1)
    d.save(update_fields=['next_attack'])
    message = (f'{duel.winner.name} #{duel.winner_id} +{duel.fame_gained} ★ · '
               f'{duel.loser.name} #{duel.loser_id} {-duel.fame_lost} ★')
    group = f'keeper.{rival.keeper.user_id}'
    transaction.on_commit(lambda: async_to_sync(get_channel_layer().group_send)(
        group, {'type': 'duel', 'message': message}))
    return d, message


def history(keeper):
    duels = Duel.objects.filter(Q(winning_keeper=keeper) | Q(losing_keeper=keeper)).select_related(
        'winner', 'loser')[:10]
    return [dict(won=match.winning_keeper_id == keeper.pk, finished=match.finished,
                 attacking=None if match.attacker_won is None else match.attacker_won == (match.winning_keeper_id == keeper.pk),
                 fame_gained=match.fame_gained, fame_lost=match.fame_lost,
                 fighters=[dict(id=d.pk, name=d.name)
                           for d in (match.winner, match.loser)], rounds=match.rounds)
            for match in duels]
