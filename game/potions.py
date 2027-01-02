from django.utils import timezone


POTIONS = {
    'might': {'name': 'Mikstura potęgi', 'stat': 'attack', 'label': 'Atak',
              'items': ['Ognisty pył', 'Rubin']},
    'guard': {'name': 'Mikstura ochrony', 'stat': 'armor', 'label': 'Pancerz',
              'items': ['Lodowa sól', 'Obsydian']},
    'life': {'name': 'Mikstura żywotności', 'stat': 'vitality', 'label': 'HP areny',
             'items': ['Leśny ekstrakt', 'Perła']},
}
REAGENTS = {
    'fire_dust': {'name': 'Ognisty pył', 'items': ['Obsydian', 'Rubin']},
    'ice_salt': {'name': 'Lodowa sól', 'items': ['Kryształ', 'Perła']},
    'forest_extract': {'name': 'Leśny ekstrakt', 'items': ['Żywica', 'Bursztyn']},
}


def active_potions(dragon, now=None):
    timestamp = (now or timezone.now()).timestamp()
    return [dict(key=key, name=spec['name'], stat=spec['stat'], label=spec['label'],
                 percent=30, expires=dragon.potions[key])
            for key, spec in POTIONS.items() if dragon.potions.get(key, 0) > timestamp]
