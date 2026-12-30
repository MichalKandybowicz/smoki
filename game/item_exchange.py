"""Orders reserve resources until another player fills them or the owner cancels."""
from datetime import datetime, time, timedelta

from django.db.models import F, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from .exchange import money, positive
from .models import ItemOrder, ItemOrderEvent, Keeper, Notification
from .rules import MARKET


ACTIONS = {'item_list', 'item_fill', 'item_buy', 'item_cancel'}


def inventory(k, item, delta):
    amount = k.inventory.get(item, 0) + delta
    if amount < 0:
        raise ValueError('Brakuje przedmiotów w magazynie.')
    if amount:
        k.inventory[item] = amount
    else:
        k.inventory.pop(item, None)
    k.save(update_fields=['inventory'])


def trade_items(k, data, now):
    action = data['action']
    if action == 'item_list':
        item, side = data.get('item'), data.get('side')
        if item not in MARKET or side not in ('buy', 'sell'):
            raise ValueError('Wybierz przedmiot i rodzaj oferty.')
        quantity, price = positive(data.get('quantity')), positive(data.get('price'))
        if quantity * price > 999999999:
            raise ValueError('Łączna wartość oferty może wynosić do 999 999 999 złota.')
        order = ItemOrder.objects.create(owner=k, side=side, item=item, price=price,
                                        quantity=quantity, remaining=quantity)
        if side == 'buy':
            money(k, -quantity * price, 'item_reserve', None, order)
        else:
            inventory(k, item, -quantity)
        kind = 'listed'
    else:
        if action == 'item_buy':
            item = data.get('item')
            if item not in MARKET:
                raise ValueError('Wybierz prawidłowy przedmiot.')
            expected = positive(data.get('order'))
            order = (ItemOrder.objects.select_for_update()
                     .filter(side='sell', item=item, cancelled=False, remaining__gt=0)
                     .exclude(owner=k).order_by('price', 'pk').first())
            if not order:
                raise ValueError('Brak aktywnych ofert sprzedaży tego przedmiotu.')
            if order.pk != expected:
                raise ValueError('Najtańsza oferta zmieniła się. Odśwież bazar i spróbuj ponownie.')
        else:
            order = ItemOrder.objects.select_for_update().filter(pk=positive(data.get('order'))).first()
            if action == 'item_fill' and order and order.side == 'sell':
                cheapest = (ItemOrder.objects.filter(side='sell', item=order.item,
                            cancelled=False, remaining__gt=0).exclude(owner=k)
                            .order_by('price', 'pk').first())
                if not cheapest or cheapest.pk != order.pk:
                    raise ValueError('Kupno jest dostępne tylko po najniższej cenie. Odśwież bazar.')
        if not order or order.cancelled or not order.remaining:
            raise ValueError('Oferta jest już zamknięta.')
        if action == 'item_cancel':
            if order.owner_id != k.pk:
                raise ValueError('Możesz anulować tylko własną ofertę.')
            quantity = order.remaining
            if order.side == 'buy':
                money(k, quantity * order.price, 'item_refund', None, order)
            else:
                inventory(k, order.item, quantity)
            order.cancelled = True
            kind = 'cancelled'
        else:
            if order.owner_id == k.pk:
                raise ValueError('Nie możesz realizować własnej oferty.')
            quantity = positive(data.get('quantity'))
            if quantity > order.remaining:
                raise ValueError('Dostępna ilość zmieniła się. Odśwież ofertę.')
            owner = Keeper.objects.select_for_update().get(pk=order.owner_id)
            value = quantity * order.price
            if order.side == 'sell':
                money(k, -value, 'item_purchase', None, order)
                inventory(k, order.item, quantity)
                money(owner, value, 'item_sale', None, order)
            else:
                inventory(k, order.item, -quantity)
                money(k, value, 'item_sale', None, order)
                inventory(owner, order.item, quantity)
            order.remaining -= quantity
            kind = 'filled'
        order.save(update_fields=['remaining', 'cancelled'])
    event = ItemOrderEvent.objects.create(order=order, actor=k, kind=kind, quantity=quantity)
    if kind == 'filled':
        Notification.objects.create(keeper_id=order.owner_id, kind='market',
            event_key=f'item:{event.pk}', title='Zrealizowano ofertę',
            detail=f'{order.item} × {quantity} · {quantity * order.price} złota', occurred=now)
    return {'listed': 'Wystawiono ofertę i zabezpieczono zasoby.',
            'filled': 'Transakcja zakończona. Zasoby trafiły do magazynu.',
            'cancelled': 'Anulowano ofertę. Zwrócono pozostałe zasoby.'}[kind]


def item_board(k):
    from django.db.models import Q
    orders = ItemOrder.objects.filter(Q(cancelled=False, remaining__gt=0) | Q(owner=k)).select_related('owner__user')
    return [dict(id=o.pk, item=o.item, side=o.side, price=o.price, quantity=o.quantity,
        remaining=o.remaining, active=not o.cancelled and o.remaining > 0,
        mine=o.owner_id == k.pk, owner=o.owner.user.username) for o in orders.order_by('-pk')]


def item_market_data(now):
    current_tz = timezone.get_current_timezone()
    today = timezone.localdate(now)
    first_day = today - timedelta(days=6)
    start = timezone.make_aware(datetime.combine(first_day, time.min), current_tz)
    days = [first_day + timedelta(days=offset) for offset in range(7)]
    summaries = {item: {'buy_count': 0, 'sell_count': 0, 'best_buy': None, 'best_sell': None}
                 for item in MARKET}
    for order in ItemOrder.objects.filter(cancelled=False, remaining__gt=0).order_by('price', 'pk'):
        summary = summaries.get(order.item)
        if not summary:
            continue
        count_key = f'{order.side}_count'
        summary[count_key] += 1
        price_key = f'best_{order.side}'
        if summary[price_key] is None or (order.side == 'sell' and order.price < summary[price_key]) or (
                order.side == 'buy' and order.price > summary[price_key]):
            summary[price_key] = order.price

    grouped = (ItemOrderEvent.objects.filter(kind='filled', occurred__gte=start, occurred__lte=now,
                                              order__item__in=MARKET)
               .annotate(day=TruncDate('occurred', tzinfo=current_tz))
               .values('order__item', 'day')
               .annotate(total_quantity=Sum('quantity'),
                         value=Sum(F('quantity') * F('order__price'))))
    history = {item: [{'date': day.isoformat(), 'quantity': 0, 'average': None}
                      for day in days] for item in MARKET}
    day_indexes = {day: index for index, day in enumerate(days)}
    for row in grouped:
        index = day_indexes.get(row['day'])
        if index is None:
            continue
        quantity = row['total_quantity']
        history[row['order__item']][index].update(
            quantity=quantity, average=round(row['value'] / quantity, 2))
    return {item: {**summary, 'history': history[item]} for item, summary in summaries.items()}
