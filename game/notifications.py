"""One inbox entry per timed activity or duel, including events while offline."""
from .models import Notification


def activity_key(dragon):
    return f'task:{dragon.pk}:{dragon.ready.isoformat()}'


def record_ready(keeper, dragons, now):
    from .rules import ROUTES, STAGES

    for d in dragons:
        # The task may still await collection after its notification is deleted.
        if not d.ready or d.ready > now or d.notified_ready == d.ready:
            continue
        if d.destination:
            kind, title, detail = 'flight', 'Powrót z wyprawy', ROUTES[d.destination][0]
        elif d.resting:
            kind, title, detail = 'rest', 'Koniec odpoczynku', 'Regeneracja zakończona'
        elif d.stage == 0:
            kind, title, detail = 'egg', 'Koniec inkubacji', 'Jajo gotowe do wyklucia'
        else:
            kind, title, detail = 'growth', 'Koniec wzrostu', f'Nowy etap · {STAGES[d.stage+1]}'
        keeper.notifications.create(dragon=d, event_key=activity_key(d), kind=kind, title=title,
                                    detail=f'{d.name} #{d.pk} · {detail}', occurred=d.ready)
        d.notified_ready = d.ready
        d.save(update_fields=['notified_ready'])


def record_duel(duel, attacker, defender):
    for dragon, rival, role in [(attacker, defender, 'Atak'), (defender, attacker, 'Obrona')]:
        won = duel.winner_id == dragon.pk
        result = 'Wygrana' if won else 'Przegrana'
        points = duel.fame_gained if won else -duel.fame_lost
        Notification.objects.create(
            keeper_id=dragon.keeper_id, dragon=dragon, event_key=f'duel:{duel.pk}',
            kind='duel', title=f'{role} · {result}',
            detail=f'{dragon.name} #{dragon.pk} vs {rival.name} #{rival.pk} · {points:+d} ★',
            occurred=duel.finished)


def inbox(keeper):
    items = keeper.notifications
    return dict(unread=items.count(),
                latest=list(items.values('id', 'dragon_id', 'report_id', 'kind', 'title', 'detail', 'occurred')[:30]))


def mark_seen(keeper, data):
    items = keeper.notifications.all()
    if data.get('id') != 'all':
        items = items.filter(pk=data.get('id'))
    items.delete()
