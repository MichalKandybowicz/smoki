from datetime import timedelta

from django.conf import settings
from django.db.models import Q

from .models import Auction, GoldEntry, Keeper


def space(keeper):
    if keeper.dragon_set.filter(released=False).count() >= keeper.capacity:
        raise ValueError('Gniazdo jest pełne. Zwolnij lub kup miejsce.')


def slot_price(keeper):
    return settings.SLOT_BASE_PRICE + max(0, keeper.capacity - 8) * settings.SLOT_PRICE_STEP


def minimum(a):
    if not a.leader_id:
        return a.start_price
    return a.price + max(settings.BID_MINIMUM_STEP, (a.price * settings.BID_STEP_PERCENT + 99) // 100)


def money(keeper, amount, reason, auction, item_order=None):
    if keeper.gold + amount < 0:
        raise ValueError('Za mało złota.')
    keeper.gold += amount
    keeper.save(update_fields=['gold'])
    GoldEntry.objects.create(keeper=keeper, delta=amount, balance=keeper.gold, reason=reason, auction=auction, item_order=item_order)


def positive(value):
    if not value or not value.isascii() or not value.isdecimal() or len(value) > 9 or int(value) < 1:
        raise ValueError('Podaj dodatnią cenę do 999 999 999 złota.')
    return int(value)


def notice(keeper, a, key, title, now):
    keeper.notifications.create(dragon_id=a.dragon_id, kind='auction', title=title,
        event_key=f'auction:{a.pk}:{key}', detail=f'{a.dragon.name} · {a.price} złota', occurred=now)


def trade(k, data, now):
    action = data['action']
    if action == 'list':
        d = k.dragon_set.get(pk=data.get('id'), released=False, listed=False)
        if d.ready or d.destination or d.resting:
            raise ValueError('Zakończ zadanie przed wystawieniem.')
        price = positive(data.get('price'))
        a = Auction.objects.create(dragon=d, seller=k, start_price=price, price=price,
            ends=now + timedelta(hours=settings.AUCTION_HOURS), commission=settings.AUCTION_COMMISSION_PERCENT)
        money(k, -settings.AUCTION_FEE, 'listing', a)
        d.listed, d.team = True, False
        d.save(update_fields=['listed', 'team'])
        return 'Wystawiono na aukcję.'
    a = Auction.objects.select_for_update().filter(pk=positive(data.get('auction'))).first()
    if not a:
        raise ValueError('Nie znaleziono aukcji.')
    if action == 'bid':
        if now >= a.ends or k.pk in (a.seller_id, a.leader_id):
            raise ValueError('Nie możesz licytować tej aukcji.')
        amount = positive(data['price']) if data.get('price') else minimum(a)
        if amount < minimum(a):
            raise ValueError(f'Minimalna oferta to {minimum(a)} złota.')
        money(k, -amount, 'bid', a)
        if a.leader_id:
            former = Keeper.objects.select_for_update().get(pk=a.leader_id)
            money(former, a.price, 'refund', a)
            notice(former, a, f'outbid:{amount}', 'Przebito ofertę. Zwrócono złoto.', now)
        a.leader, a.price = k, amount
        extended = a.ends - now < timedelta(minutes=settings.AUCTION_EXTENSION_WINDOW_MINUTES)
        if extended:
            a.ends = now + timedelta(minutes=settings.AUCTION_EXTENSION_MINUTES)
        a.save(update_fields=['leader', 'price', 'ends'])
        if extended:
            return f'Przyjęto ofertę. Do końca aukcji pozostało {settings.AUCTION_EXTENSION_MINUTES} min.'
        return 'Przyjęto ofertę i zabezpieczono złoto.'
    if now < a.ends:
        raise ValueError('Aukcja jeszcze trwa.')
    if action == 'payout' and k.pk == a.seller_id and a.leader_id and not a.paid:
        fee = (a.price * a.commission + 99) // 100
        money(k, a.price, 'sale', a)
        money(k, -fee, 'commission', a)
        a.paid = True
        a.save(update_fields=['paid'])
        return 'Odebrano złoto po potrąceniu prowizji.'
    if action == 'claim' and k.pk == (a.leader_id or a.seller_id) and not a.claimed:
        d = a.dragon
        if a.leader_id:
            space(k)
            d.keeper = k
            d.breeding_id = None
        d.listed = False
        d.save(update_fields=['keeper', 'listed', 'breeding_id'])
        a.claimed = True
        a.save(update_fields=['claimed'])
        return 'Odebrano do gniazda.'
    raise ValueError('Brak nagrody do odebrania.')


def board(k, now):
    from .rules import attributes, STAGES
    from .arena import combat_stats
    from .genetics import visible, perk_info
    rows = []
    auctions = Auction.objects.filter(Q(ends__gt=now) | Q(seller=k) | Q(leader=k) |
        Q(goldentry__keeper=k, goldentry__reason='bid')).distinct().select_related('dragon')
    bids = set(GoldEntry.objects.filter(keeper=k, reason='bid').values_list('auction_id', flat=True))
    for a in auctions.order_by('-id'):
        active = now < a.ends
        if not active and not a.announced:
            for owner in [a.seller, a.leader] if a.leader_id else [a.seller]:
                notice(owner, a, 'end', 'Aukcja zakończona', now)
            a.announced = True
            a.save(update_fields=['announced'])
        mine = a.seller_id == k.pk
        rows.append(dict(id=a.pk, name=a.dragon.name, egg=not a.dragon.stage, price=a.price,
            tier=a.dragon.tier, element=a.dragon.element, sex=a.dragon.sex,
            age=STAGES[a.dragon.stage], stage=a.dragon.stage, hp=a.dragon.hp, max_hp=a.dragon.max_hp,
            fame=a.dragon.fame, expedition_total=round(sum(attributes(a.dragon).values()), 2),
            combat_total=round(sum(combat_stats(a.dragon).values()), 2),
            perks=[perk_info(key) for key in visible(a.dragon)],
            minimum=minimum(a), ends=a.ends, active=active, mine=mine, bid=a.pk in bids,
            can_bid=active and not mine and k.pk != a.leader_id,
            claim=not active and not a.claimed and k.pk == (a.leader_id or a.seller_id),
            payout=not active and mine and bool(a.leader_id) and not a.paid))
    return rows
