from datetime import timedelta
from uuid import uuid4
from unittest.mock import patch

from django.test import TestCase
from django.contrib.auth.models import User
from django.core.management import call_command, CommandError
from io import StringIO
from django.utils import timezone
from .models import Keeper, Dragon, Auction, ItemOrder, ItemOrderEvent, GoldEntry
from .rules import MARKET


class ItemExchangeTests(TestCase):
    def setUp(self):
        self.owner = Keeper.objects.create(user=User.objects.create_user('owner'),
                                          gold=1000, inventory={'Rubin': 10})
        self.buyer = Keeper.objects.create(user=User.objects.create_user('buyer'),
                                          gold=500, inventory={'Rubin': 5})

    def act(self, keeper, action, status=200, **data):
        self.client.force_login(keeper.user)
        response = self.client.post('/state/', dict({'action': action, 'token': str(uuid4())}, **data))
        self.assertEqual(response.status_code, status, response.content[:200])
        return response

    def test_sell_partial_cancel_and_retries(self):
        token = str(uuid4())
        for _ in range(2):
            self.act(self.owner, 'item_list', token=token, side='sell', item='Rubin', price=20, quantity=10)
        order = ItemOrder.objects.get()
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.inventory, {})
        self.act(self.owner, 'item_fill', 400, order=order.pk, quantity=1)
        self.act(self.buyer, 'item_fill', 400, order=order.pk, quantity=11)
        token = str(uuid4())
        for _ in range(2):
            self.act(self.buyer, 'item_fill', token=token, order=order.pk, quantity=3)
        self.act(self.buyer, 'item_cancel', 400, order=order.pk)
        self.act(self.owner, 'item_cancel', order=order.pk)
        self.act(self.owner, 'item_cancel', 400, order=order.pk)
        self.act(self.buyer, 'item_fill', 400, order=order.pk, quantity=1)
        self.owner.refresh_from_db()
        self.buyer.refresh_from_db()
        self.assertEqual((self.owner.gold, self.buyer.gold), (1060, 440))
        self.assertEqual((self.owner.inventory['Rubin'], self.buyer.inventory['Rubin']), (7, 8))
        self.assertEqual(ItemOrderEvent.objects.count(), 3)
        self.assertEqual(GoldEntry.objects.filter(item_order=order).count(), 2)

    def test_buy_escrow_and_fill(self):
        self.act(self.owner, 'item_list', side='buy', item='Rubin', price=30, quantity=10)
        order = ItemOrder.objects.get()
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.gold, 700)
        self.act(self.buyer, 'item_fill', 400, order=order.pk, quantity=6)
        self.act(self.buyer, 'item_fill', order=order.pk, quantity=5)
        self.act(self.owner, 'item_cancel', order=order.pk)
        self.owner.refresh_from_db()
        self.buyer.refresh_from_db()
        self.assertEqual((self.owner.gold, self.buyer.gold), (850, 650))
        self.assertEqual(self.owner.inventory['Rubin'], 15)
        self.assertEqual(self.buyer.inventory, {})
        self.assertEqual(self.owner.notifications.filter(kind='market').count(), 1)

    def test_invalid_orders_rollback(self):
        for params in [
            dict(item='Rubin', side='sell', price=20, quantity=11),
            dict(item='Rubin', side='buy', price=200, quantity=10),
            dict(item='Rubin', side='sell', price=0, quantity=1),
            dict(item='fake', side='sell', price=20, quantity=1),
        ]:
            self.act(self.owner, 'item_list', 400, **params)
        self.assertFalse(ItemOrder.objects.exists())
        self.assertFalse(GoldEntry.objects.exists())

    def test_item_buy_requires_an_available_offer(self):
        self.act(self.buyer, 'item_buy', 400, item='Rubin', order=1, quantity=1)

    def test_item_buy_uses_lowest_other_offer_and_rejects_stale_selection(self):
        self.act(self.owner, 'item_list', side='sell', item='Rubin', price=20, quantity=2)
        self.act(self.buyer, 'item_list', side='sell', item='Rubin', price=1, quantity=1)
        seller = Keeper.objects.create(user=User.objects.create_user('cheap'), inventory={'Rubin': 2})
        self.act(seller, 'item_list', side='sell', item='Rubin', price=10, quantity=2)
        stale = ItemOrder.objects.get(owner=self.owner)
        self.act(self.buyer, 'item_fill', 400, order=stale.pk, quantity=1)
        newer = Keeper.objects.create(user=User.objects.create_user('newer'), inventory={'Rubin': 2})
        self.act(newer, 'item_list', side='sell', item='Rubin', price=5, quantity=2)
        cheapest = ItemOrder.objects.get(owner=newer)
        tied_seller = Keeper.objects.create(user=User.objects.create_user('tied'), inventory={'Rubin': 1})
        self.act(tied_seller, 'item_list', side='sell', item='Rubin', price=5, quantity=1)
        tied = ItemOrder.objects.get(owner=tied_seller)

        self.act(self.buyer, 'item_buy', 400, item='Rubin', order=stale.pk, quantity=1)
        self.act(self.buyer, 'item_buy', 400, item='Rubin', order=tied.pk, quantity=1)
        token = str(uuid4())
        for _ in range(2):
            self.act(self.buyer, 'item_buy', token=token, item='Rubin', order=cheapest.pk, quantity=1)

        self.buyer.refresh_from_db()
        newer.refresh_from_db()
        self.assertEqual(self.buyer.gold, 495)
        self.assertEqual(self.buyer.inventory['Rubin'], 5)
        self.assertEqual(newer.gold, 5)
        cheapest.refresh_from_db()
        self.assertEqual(cheapest.remaining, 1)
        self.assertEqual(ItemOrderEvent.objects.filter(order=cheapest, kind='filled').count(), 1)


    def test_item_market_shows_offer_counts_and_seven_day_weighted_averages(self):
        now = timezone.now()
        ItemOrder.objects.create(owner=self.owner, side='sell', item='Rubin', price=30,
                                 quantity=5, remaining=5)
        ItemOrder.objects.create(owner=self.buyer, side='sell', item='Rubin', price=40,
                                 quantity=2, remaining=2)
        ItemOrder.objects.create(owner=self.buyer, side='buy', item='Rubin', price=12,
                                 quantity=3, remaining=3)
        for price, quantity in ((10, 3), (20, 1), (100, 2)):
            order = ItemOrder.objects.create(owner=self.owner, side='sell', item='Rubin',
                price=price, quantity=quantity, remaining=0)
            event = ItemOrderEvent.objects.create(order=order, actor=self.buyer,
                kind='filled', quantity=quantity)
            occurred = now-timedelta(days=1) if price != 100 else now-timedelta(days=9)
            ItemOrderEvent.objects.filter(pk=event.pk).update(occurred=occurred)

        self.client.force_login(self.buyer.user)
        response = self.client.get('/state/')
        self.assertEqual(response.status_code, 200)
        state = response.json()
        market = state['item_market']['Rubin']
        self.assertEqual((market['sell_count'], market['buy_count']), (2, 1))
        self.assertEqual((market['best_sell'], market['best_buy']), (30, 12))
        self.assertEqual(len(market['history']), 7)
        yesterday = timezone.localdate(now)-timedelta(days=1)
        day = next(row for row in market['history'] if row['date']==yesterday.isoformat())
        self.assertEqual((day['quantity'], day['average']), (4, 12.5))
        self.assertTrue(all(row['average'] is None for row in market['history']
                            if row['date']!=yesterday.isoformat()))
        empty_item = next(item for item in state['market'] if item!='Rubin')
        empty = state['item_market'][empty_item]
        self.assertEqual((empty['sell_count'], empty['buy_count'], empty['best_sell'],
                          empty['best_buy']), (0, 0, None, None))
        self.assertTrue(all(day['average'] is None for day in empty['history']))

    def test_late_bid_extends_once(self):
        egg = Dragon.egg(self.owner, 'Astra')
        now = timezone.now()
        ends = now + timedelta(minutes=4)
        auction = Auction.objects.create(dragon=egg, seller=self.owner, start_price=100,
            price=100, ends=ends, commission=5)
        token = str(uuid4())
        with patch('game.views.timezone.now', return_value=now):
            self.act(self.buyer, 'bid', token=token, auction=auction.pk)
        with patch('game.views.timezone.now', return_value=now+timedelta(minutes=1)):
            self.act(self.buyer, 'bid', token=token, auction=auction.pk)
        auction.refresh_from_db()
        self.assertEqual(auction.ends, now+timedelta(minutes=5))
        self.act(self.owner, 'bid', 400, auction=auction.pk)
        auction.refresh_from_db()
        self.assertEqual(auction.ends, now+timedelta(minutes=5))

    def test_early_bid_preserves_end_and_later_bid_resets_countdown(self):
        egg = Dragon.egg(self.owner, 'Astra')
        now = timezone.now()
        ends = now+timedelta(minutes=5)
        auction = Auction.objects.create(dragon=egg, seller=self.owner, start_price=100,
            price=100, ends=ends, commission=5)
        with patch('game.views.timezone.now', return_value=now):
            self.act(self.buyer, 'bid', auction=auction.pk)
        auction.refresh_from_db()
        self.assertEqual(auction.ends, ends)
        other = Keeper.objects.create(user=User.objects.create_user('other'), gold=1000)
        later = now+timedelta(minutes=4)
        with patch('game.views.timezone.now', return_value=later):
            self.act(other, 'bid', auction=auction.pk)
        auction.refresh_from_db()
        self.assertEqual(auction.ends, later+timedelta(minutes=5))
        with patch('game.views.timezone.now', return_value=auction.ends):
            self.act(self.buyer, 'bid', 400, auction=auction.pk)


class SeedMarketTests(TestCase):
    def seed(self):
        call_command('seed_market', stdout=StringIO())

    def test_seed_market_creates_offers_and_recent_trade_history_for_every_item(self):
        self.seed()

        for item in MARKET:
            orders = ItemOrder.objects.filter(item=item, cancelled=False, remaining__gt=0)
            self.assertEqual(orders.filter(side='buy').count(), 2)
            self.assertEqual(orders.filter(side='sell').count(), 2)
            self.assertEqual(ItemOrderEvent.objects.filter(
                order__item=item, kind='filled', occurred__gte=timezone.now()-timedelta(days=7)
            ).count(), 6)

        simulated_users = User.objects.filter(username__startswith='symulacja_gieldy_')
        self.assertEqual(simulated_users.count(), 4)
        self.assertTrue(all(not user.is_active and not user.has_usable_password()
                            for user in simulated_users))

    def test_seed_market_is_idempotent(self):
        self.seed()
        counts = (User.objects.count(), ItemOrder.objects.count(), ItemOrderEvent.objects.count())

        self.seed()

        self.assertEqual((User.objects.count(), ItemOrder.objects.count(),
                          ItemOrderEvent.objects.count()), counts)

    def test_seed_market_aborts_without_changes_on_username_collision(self):
        User.objects.create_user('symulacja_gieldy_kupujacy_1')

        with self.assertRaises(CommandError):
            self.seed()

        self.assertEqual(User.objects.count(), 1)
        self.assertFalse(Keeper.objects.exists())
        self.assertFalse(ItemOrder.objects.exists())

    def test_player_can_buy_and_fill_a_simulated_offer(self):
        self.seed()
        player = Keeper.objects.create(
            user=User.objects.create_user('market_player'), gold=5_000,
            inventory={'Żywica': 1})

        self.client.force_login(player.user)
        sell_order = ItemOrder.objects.filter(
            item='Żywica', side='sell', cancelled=False, remaining__gt=0
        ).order_by('price', 'pk').first()
        response = self.client.post('/state/', {
            'action': 'item_buy', 'item': 'Żywica', 'order': sell_order.pk,
            'quantity': 1, 'token': '81a0ff92-23cb-4e8d-ae2d-2f712e153caf',
        })
        self.assertEqual(response.status_code, 200, response.content[:200])

        buy_order = ItemOrder.objects.filter(
            item='Żywica', side='buy', cancelled=False, remaining__gt=0
        ).order_by('-price', 'pk').first()
        response = self.client.post('/state/', {
            'action': 'item_fill', 'order': buy_order.pk, 'quantity': 1,
            'token': '564efb72-54bd-4eba-83c4-3cdd26a5f2e5',
        })
        self.assertEqual(response.status_code, 200, response.content[:200])

        player.refresh_from_db()
        self.assertEqual(player.inventory['Żywica'], 1)
        self.assertGreater(player.gold, 5_000 - sell_order.price)


from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from django.db import close_old_connections, connection, connections
from django.test import Client, TransactionTestCase


class ItemOrderRaceTests(TransactionTestCase):
    def test_only_one_buyer_receives_last_item(self):
        if connection.creation.is_in_memory_db(connection.settings_dict['NAME']):
            self.skipTest('Test blokad wymaga plikowej bazy SQLite.')
        seller = Keeper.objects.create(user=User.objects.create_user('seller'), gold=0)
        order = ItemOrder.objects.create(owner=seller, side='sell', item='Rubin',
                                        price=10, quantity=1, remaining=1)
        clients = []
        for name in ('one', 'two'):
            buyer = Keeper.objects.create(user=User.objects.create_user(name), gold=100)
            client = Client()
            client.force_login(buyer.user)
            clients.append(client)
        barrier = Barrier(2)

        def fill(client):
            close_old_connections()
            try:
                barrier.wait(timeout=5)
                return client.post('/state/', dict(action='item_fill', order=order.pk,
                    quantity=1, token=str(uuid4()))).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(fill, clients)), [200, 400])
        seller.refresh_from_db()
        self.assertEqual(seller.gold, 10)
        self.assertEqual(sum(k.inventory.get('Rubin', 0) for k in Keeper.objects.all()), 1)
        self.assertEqual(sum(Keeper.objects.values_list('gold', flat=True)), 200)
