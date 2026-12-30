"""Server-owned genetics. The order of the three genes is the reveal order."""
from dataclasses import asdict, dataclass
from random import SystemRandom

rng = SystemRandom()
BASE_TIER = 1
TIER_STEP = 5
TIERS = {
    1: ('Pospolity', '#ffffff'),
    2: ('Niepospolity', '#63df92'),
    3: ('Rzadki', '#63afff'),
    4: ('Epicki', '#c18aff'),
    5: ('Legendarny', '#ff953e'),
    6: ('Mityczny', '#ffda42'),
}
# Integer averages: lower, same, higher. Half steps: lower, higher.
INTEGER_ODDS = {
    1: (0, 70, 30), 2: (10, 70, 20), 3: (15, 70, 15),
    4: (20, 70, 10), 5: (25, 70, 5), 6: (30, 70, 0),
}
HALF_ODDS = {1: (40, 60), 2: (42, 58), 3: (45, 55), 4: (48, 52), 5: (49, 51)}
MUTATION_PERCENT = 30
GENES = ('element', 'strength', 'speed', 'luck', 'defense', 'stamina')
REVEAL_STAGES = (1, 2, 3)


def quality(tier):
    name, color = TIERS[tier]
    return dict(tier=tier, name=name, color=color, bonus=tier*TIER_STEP)


def scaled(base, tier):
    if tier not in TIERS:
        raise ValueError('Nieprawidłowa jakość.')
    return base * (100 + tier * TIER_STEP) / 100


def average_tier(a, b):
    if a not in TIERS or b not in TIERS:
        raise ValueError('Nieprawidłowa jakość rodzica.')
    return (a+b)/2


def tier_odds(a, b):
    average = average_tier(a, b)
    low = int(average)
    if low == average:
        return {low+i: p for i, p in enumerate(INTEGER_ODDS[low], -1) if p}
    return {low+i: p for i, p in enumerate(HALF_ODDS[low]) if p}


def inherit_tier(a, b):
    roll = rng.randrange(100)
    for tier, chance in tier_odds(a, b).items():
        if roll < chance:
            return tier
        roll -= chance
    raise ValueError('Niepełny rozkład jakości.')


@dataclass(frozen=True)
class Perk:
    name: str
    description: str
    effect: str
    value: int
    icon: str
    available: bool = True


PERKS = {
    'strong': Perk('Silny', '+3 do siły, czyli 3 złota za lot przed premią regionu.', 'strength', 3, '⚔'),
    'swift': Perk('Chyży', '+3 do szybkości. Lot trwa o 6% czasu bazowego krócej.', 'speed', 3, '➤'),
    'lucky': Perk('Szczęściarz', '+3 do szczęścia, czyli +15 p.p. szansy na łup w każdym miejscu.', 'luck', 3, '☘'),
    'tracker': Perk('Tropiciel', '+8 złota za lot przed premią regionu.', 'gold', 8, '◈'),
    'iron': Perk('Łuski z żelaza', 'Lot kosztuje o 3 HP mniej, minimum 1 HP.', 'protection', 3, '⬟'),
    'wind': Perk('Wiatr w skrzydłach', 'Lot krótszy o 15% po uwzględnieniu szybkości.', 'flight_discount', 15, '≋'),
    'resonance': Perk('Rezonans', 'Podwaja premię za zgodny żywioł.', 'element_multiplier', 2, '✧'),
}


def perk_info(key):
    return dict(id=key, **asdict(PERKS[key]))


def eligible(excluded=()):
    return [key for key, perk in PERKS.items() if perk.available and key not in excluded]


def initial_perks():
    return rng.sample(eligible(), 3)


def inherit_perks(mother, father):
    first = rng.choice(mother)
    second = rng.choice([key for key in father if key != first])
    union = set(mother) | set(father)
    inherited = sorted(union - {first, second})
    mutations = eligible(union)
    mutate = rng.randrange(100) < MUTATION_PERCENT
    pool = (mutations or inherited) if mutate else (inherited or mutations)
    return [first, second, rng.choice(pool)]


def visible(d):
    return [key for key, stage in zip(d.perk_ids, REVEAL_STAGES) if stage <= d.stage]


def effect(d, kind, default=0):
    values = [PERKS[key].value for key in visible(d) if PERKS[key].effect == kind]
    return sum(values) if values else default


def breeding_config():
    return dict(tiers={i: quality(i) for i in TIERS}, mutation=MUTATION_PERCENT,
                odds={a+b: tier_odds(a, b) for a in TIERS for b in TIERS})
