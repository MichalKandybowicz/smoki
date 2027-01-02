"""Transactional completion shared by HTTP and the background worker."""
from django.db import transaction
from django.utils import timezone

from .models import Dragon, GoldEntry, Keeper
from .rules import play


def complete_ready(keeper, now):
    """Caller holds the keeper lock inside an atomic transaction."""
    completed = 0
    for dragon in keeper.dragon_set.filter(released=False, listed=False, ready__lte=now).order_by('ready', 'pk'):
        action = 'collect' if dragon.destination else 'rest' if dragon.resting else 'grow'
        before = keeper.gold
        play(keeper, {'action': action, 'id': dragon.pk}, dragon.ready)
        if keeper.gold != before:
            GoldEntry.objects.create(keeper=keeper, reason='collect', delta=keeper.gold-before, balance=keeper.gold)
        completed += 1
    return completed


def process_ready():
    now = timezone.now()
    ids = list(Dragon.objects.filter(released=False, listed=False, ready__lte=now)
               .values_list('keeper_id', flat=True).distinct())
    count = 0
    for keeper_id in ids:
        with transaction.atomic():
            keeper = Keeper.objects.select_for_update().get(pk=keeper_id)
            count += complete_ready(keeper, now)
    return count
