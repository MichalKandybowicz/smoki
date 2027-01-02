from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from .models import Dragon, ExpeditionReport, Keeper
from .rules import route


class ExpeditionMultiplierTests(TestCase):
    def setUp(self):
        user = User.objects.create_user(username='scout')
        self.client.force_login(user)
        self.keeper, _ = Keeper.objects.get_or_create(user=user)
        self.dragon = Dragon.egg(self.keeper, 'Echo')
        self.dragon.stage = 3
        self.dragon.team = True
        self.dragon.defense = 20
        self.dragon.save()

    def act(self, action, **data):
        return self.client.post('/state/', dict(action=action, id=self.dragon.pk,
                                               token=str(uuid4()), **data))

    def test_scaled_flight_rewards_and_retry(self):
        r = route(self.dragon, 'las')
        start = timezone.now()
        token = str(uuid4())
        data = dict(action='fly', id=self.dragon.pk, key='las', multiplier=8, token=token)
        with patch('game.views.timezone.now', return_value=start):
            self.assertEqual(self.client.post('/state/', data).status_code, 200)
            self.assertEqual(self.client.post('/state/', data).status_code, 200)
        self.dragon.refresh_from_db()
        self.assertEqual(self.dragon.wounds, r['damage'] * 8)
        self.assertEqual(self.dragon.ready, start + timedelta(seconds=r['seconds'] * 8))
        self.assertEqual(ExpeditionReport.objects.count(), 1)
        self.assertEqual(self.act('collect').status_code, 400)
        Dragon.objects.filter(pk=self.dragon.pk).update(ready=start)
        gold = self.keeper.gold
        with patch('game.rules.random.randint', return_value=1), patch('game.rules.random.randrange', return_value=0):
            result = self.act('collect').json()
        report = ExpeditionReport.objects.get()
        self.assertEqual(report.multiplier, 8)
        self.assertEqual(report.gold, (r['gold'] + 1) * 8)
        self.assertEqual(report.fame, 8)
        self.assertEqual(report.quantity, self.dragon.stage * 8)
        self.assertEqual(result['gold'], gold + report.gold)
        self.assertEqual(result['knowledge']['las'], 5)
        self.assertEqual(self.act('collect').status_code, 400)

    def test_invalid_multipliers_do_not_start_flight(self):
        for value in ('0', '9', '-1', '1.5', 'abc', ''):
            with self.subTest(value=value):
                self.assertEqual(self.act('fly', key='las', multiplier=value).status_code, 400)
        self.assertFalse(ExpeditionReport.objects.exists())
        self.dragon.refresh_from_db()
        self.assertIsNone(self.dragon.ready)
        self.assertEqual(self.dragon.wounds, 0)

    def test_total_hp_required_and_exact_hp_allowed(self):
        damage = route(self.dragon, 'las')['damage'] * 8
        Dragon.objects.filter(pk=self.dragon.pk).update(wounds=self.dragon.max_hp-damage+1)
        self.assertEqual(self.act('fly', key='las', multiplier=8).status_code, 400)
        self.assertFalse(ExpeditionReport.objects.exists())
        Dragon.objects.filter(pk=self.dragon.pk).update(wounds=self.dragon.max_hp-damage)
        self.assertEqual(self.act('fly', key='las', multiplier=8).status_code, 200)
        self.dragon.refresh_from_db()
        self.assertEqual(self.dragon.hp, 0)

    def test_default_multiplier_and_ownership(self):
        other = User.objects.create_user(username='other')
        self.client.force_login(other)
        Keeper.objects.get_or_create(user=other)
        self.assertEqual(self.act('fly', key='las', multiplier=8).status_code, 400)
        self.client.force_login(self.keeper.user)
        self.assertEqual(self.act('fly', key='las').status_code, 200)
        self.assertEqual(ExpeditionReport.objects.get().multiplier, 1)

    def test_multiple_items_and_empty_loot(self):
        for roll, expected in ((0, {'Żywica': 1, 'Skóra': 1, 'Leśny ekstrakt': 1}), (9999, {})):
            with self.subTest(roll=roll):
                Dragon.objects.filter(pk=self.dragon.pk).update(wounds=0, luck=1)
                self.assertEqual(self.act('fly', key='las').status_code, 200)
                Dragon.objects.filter(pk=self.dragon.pk).update(ready=timezone.now())
                with patch('game.rules.random.randrange', return_value=roll), patch(
                    'game.rules.random.choice', side_effect=['Żywica', 'Skóra', 'Leśny ekstrakt']
                ):
                    self.assertEqual(self.act('collect').status_code, 200)
                report = ExpeditionReport.objects.latest('pk')
                self.assertEqual(report.loot, expected)
                self.assertEqual(report.quantity, sum(expected.values()))
                self.keeper.refresh_from_db()
                before = dict(self.keeper.inventory)
                self.assertEqual(self.act('collect').status_code, 400)
                self.keeper.refresh_from_db()
                self.assertEqual(self.keeper.inventory, before)

    def test_all_routes_have_valid_shared_item_pools(self):
        from .rules import MARKET, ROUTES, ROUTE_ITEMS
        self.assertEqual(set(ROUTES), set(ROUTE_ITEMS))
        for key, items in ROUTE_ITEMS.items():
            self.assertGreater(len(set(items)), 1)
            self.assertTrue(set(items) <= set(MARKET))
            self.assertEqual(route(self.dragon, key)['items'], items)
        self.assertIn('Skóra', ROUTE_ITEMS['las'])
        self.assertIn('Skóra', ROUTE_ITEMS['rzeka'])
