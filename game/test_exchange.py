from datetime import timedelta
from uuid import uuid4

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.utils import timezone

from .models import Auction, Dragon, GoldEntry, Keeper


class ExchangeTests(TestCase):
    def setUp(self):
        self.players = []
        for name in ('Ada', 'Jan', 'Ewa'):
            user = User.objects.create_user(name)
            keeper = Keeper.objects.create(user=user, gold=1000)
            client = Client()
            client.force_login(user)
            self.players.append((keeper, client))
        self.egg = Dragon.egg(self.players[0][0], 'Astra')

    def act(self, player, action, status=200, **params):
        response = self.players[player][1].post('/state/', dict(
            {'action': action, 'token': str(uuid4()), 'id': self.egg.pk}, **params))
        self.assertEqual(response.status_code, status, response.content[:200])
        return response.json()

    def listed(self):
        token = str(uuid4())
        for _ in range(2):
            self.act(0, 'list', price=201, token=token)
        auction = Auction.objects.get()
        self.assertAlmostEqual((auction.ends-timezone.now()).total_seconds(), 48*3600, delta=3)
        return auction.pk

    def test_sale_and_refund(self):
        auction = self.listed()
        self.act(0, 'grow', 400)
        self.act(0, 'bid', 400, auction=auction)
        self.act(0, 'surrender', 400, confirmed='yes')
        self.act(1, 'bid', auction=auction)
        self.act(2, 'bid', 400, auction=auction, price=211)
        self.act(2, 'bid', 400, auction=auction, price=1001)
        self.act(2, 'bid', auction=auction)
        self.assertEqual(list(Keeper.objects.order_by('pk').values_list('gold', flat=True)), [950, 1000, 788])
        self.assertTrue(self.players[1][0].notifications.filter(kind='auction').exists())
        self.act(2, 'claim', 400, auction=auction)
        Auction.objects.update(ends=timezone.now()-timedelta(seconds=1))
        self.act(1, 'bid', 400, auction=auction)
        self.act(0, 'payout', auction=auction)
        self.act(0, 'payout', 400, auction=auction)
        buyer = self.players[2][0]
        for i in range(8):
            Dragon.egg(buyer, str(i))
        self.act(2, 'claim', 400, auction=auction)
        self.act(2, 'surrender', confirmed='yes', id=buyer.dragon_set.first().pk)
        self.act(2, 'claim', auction=auction)
        self.act(2, 'claim', 400, auction=auction)
        self.egg.refresh_from_db()
        self.assertEqual(self.egg.keeper, buyer)
        self.assertFalse(self.egg.listed)
        self.assertEqual(list(GoldEntry.objects.order_by('pk').values_list('delta', flat=True)),
                         [-50, -201, -212, 201, 212, -11])

    def test_no_bids(self):
        pk = self.listed()
        Auction.objects.update(ends=timezone.now())
        self.act(1, 'claim', 400, auction=pk)
        self.act(0, 'claim', auction=pk)
        self.act(0, 'claim', 400, auction=pk)
        self.assertEqual(Keeper.objects.get(pk=self.egg.keeper_id).gold, 950)

    def test_keeper_and_team(self):
        self.act(0, 'surrender', 400)
        self.act(0, 'join', 400)
        k = self.players[0][0]
        for i in range(7):
            d = Dragon.egg(k, str(i))
            d.stage = 1
            d.save()
            self.act(0, 'join', 400 if i==6 else 200, id=d.pk)
        self.act(0, 'buy', 400, name='Luna')
        self.act(0, 'surrender', confirmed='yes')
        token = str(uuid4())
        for _ in range(2):
            self.act(0, 'buy', name='Luna', token=token)
        self.assertEqual(k.dragon_set.get(name='Luna').tier, 1)
        self.assertEqual(k.dragon_set.filter(released=False).count(), 8)


from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import close_old_connections, connection, connections
from django.test import TransactionTestCase


class ConcurrentClaimTests(TransactionTestCase):
    def test_simultaneous_payout(self):
        if connection.creation.is_in_memory_db(connection.settings_dict['NAME']):
            self.skipTest('Test blokad SQLite wymaga plikowej bazy testowej.')
        seller = Keeper.objects.create(user=User.objects.create_user('sprzedawca'))
        buyer = Keeper.objects.create(user=User.objects.create_user('kupiec'))
        egg = Dragon.egg(seller, 'Astra')
        auction = Auction.objects.create(dragon=egg, seller=seller, leader=buyer,
            start_price=100, price=100, ends=timezone.now(), commission=5)
        clients = [Client(), Client()]
        for client in clients:
            client.force_login(seller.user)
        start = Barrier(2)

        def claim(client):
            close_old_connections()
            try:
                start.wait(timeout=5)
                return client.post('/state/', dict(action='payout', auction=auction.pk,
                                                   token=str(uuid4()))).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(claim, clients)), [200, 400])
        seller.refresh_from_db()
        self.assertEqual(seller.gold, 95)
        self.assertEqual(GoldEntry.objects.filter(auction=auction, reason='sale').count(), 1)
