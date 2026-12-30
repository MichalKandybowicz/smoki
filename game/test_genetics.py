from collections import Counter
from dataclasses import replace
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from . import genetics as g
from .arena import combat_stats
from .models import Dragon, Keeper
from .rules import attributes


class GeneticsTests(SimpleTestCase):
    def test_all_tier_rolls(self):
        # Indexed by the sum of parental tiers, independent of production tables.
        expected = {
            2: {1: 70, 2: 30}, 3: {1: 40, 2: 60},
            4: {1: 10, 2: 70, 3: 20}, 5: {2: 42, 3: 58},
            6: {2: 15, 3: 70, 4: 15}, 7: {3: 45, 4: 55},
            8: {3: 20, 4: 70, 5: 10}, 9: {4: 48, 5: 52},
            10: {4: 25, 5: 70, 6: 5}, 11: {5: 49, 6: 51},
            12: {5: 30, 6: 70},
        }
        for a in range(1, 7):
            for b in range(1, 7):
                with self.subTest(a=a, b=b), patch.object(g.rng, 'randrange', side_effect=range(100)):
                    mean = (a+b)/2
                    self.assertEqual(g.average_tier(a, b), mean)
                    counts = Counter(g.inherit_tier(a, b) for _ in range(100))
                    self.assertEqual(counts, expected[a+b])
                    self.assertEqual(g.tier_odds(a, b), counts)
                    self.assertTrue(all(1 <= t <= 6 and abs(t-mean) <= 1 for t in counts))

    def test_invalid_tiers(self):
        for bad in [0, -1, 7, 2.5]:
            with self.assertRaises(ValueError):
                g.inherit_tier(1, bad)
            with self.assertRaises(ValueError):
                g.scaled(5, bad)

    def test_perk_pools(self):
        mother = ['strong', 'swift', 'lucky']
        father = ['wind', 'tracker', 'iron']
        for other in (father, mother, ['strong', 'tracker', 'swift']):
            union = set(mother + other)
            mutations = 0
            with patch.object(g.rng, 'randrange', side_effect=range(100)):
                for _ in range(100):
                    genes = g.inherit_perks(mother, other)
                    self.assertEqual(len(set(genes)), 3)
                    self.assertIn(genes[0], mother)
                    self.assertIn(genes[1], other)
                    mutations += genes[2] not in union
            self.assertEqual(mutations, 30)

    def test_unique_candidates_and_fallback(self):
        a = ['strong', 'swift', 'lucky']
        b = ['strong', 'wind', 'lucky']
        with patch.object(g.rng, 'choice', side_effect=lambda pool: pool[0]) as choice:
            with patch.object(g.rng, 'randrange', return_value=30):
                self.assertEqual(g.inherit_perks(a, b), ['strong', 'wind', 'lucky'])
                self.assertEqual(choice.call_args_list[1].args[0], ['wind', 'lucky'])
                self.assertEqual(choice.call_args.args[0], ['lucky', 'swift'])
            disabled = {k: replace(v, available=False) for k, v in g.PERKS.items() if k not in a}
            with patch.dict(g.PERKS, disabled), patch.object(g.rng, 'randrange', return_value=29):
                self.assertEqual(g.inherit_perks(a, a), a)
                self.assertEqual(set(g.initial_perks()), set(a))
                with patch.dict(g.PERKS, {'new': g.Perk('Nowy', 'Opis', 'gold', 1, '*')}):
                    self.assertEqual(g.inherit_perks(a, a)[2], 'new')

    def test_base_stats_and_revealed_effects(self):
        d = Dragon(stage=3, strength=10, speed=5, luck=5, stamina=5, defense=5,
                   perk_ids=['tracker', 'resonance', 'strong'], combat={'attack': 1})
        for d.tier in range(1, 7):
            factor = 1 + .05*d.tier
            for _ in range(2):
                self.assertAlmostEqual(attributes(d)['strength'], 10*factor + 3 + 3)
                self.assertAlmostEqual(combat_stats(d)['attack'], 16*factor + 2)
                self.assertEqual(d.max_hp, round(g.scaled(70, d.tier)) + 87)
                self.assertEqual(d.strength, 10)
                self.assertEqual(g.effect(d, 'element_multiplier', 1), 2)
        d.stage = 0
        self.assertEqual(g.effect(d, 'element_multiplier', 1), 1)
        self.assertEqual(attributes(d)['strength'], 13)


class BreedingTests(TestCase):
    def setUp(self):
        keeper = Keeper.objects.create(user=User.objects.create_user('Luna'))
        self.client.force_login(keeper.user)
        self.m = Dragon.egg(keeper, 'Nova', 'F')
        self.f = Dragon.egg(keeper, 'Sol', 'M')
        for d, tier in [(self.m, 3), (self.f, 4)]:
            d.stage = 3
            d.tier = tier
            d.save()
        state = self.client.get('/state/').json()
        self.assertEqual(state['genetics']['odds']['7'], {'3': 45, '4': 55})
        self.data = dict(action='breed', mother=self.m.pk, father=self.f.pk,
                         breeding_id=state['breeding_id'], name='Iris')

    def test_persistence_and_retry(self):
        start = timezone.now()
        response = self.client.post('/state/', dict(self.data, tier=6, perk_ids=['fake'])).json()
        egg = Dragon.objects.get(pk=response['selected'])
        self.assertIn(egg.tier, (3, 4))
        self.assertGreaterEqual(egg.created_at, start)
        self.assertEqual((egg.mother, egg.father), (self.m, self.f))
        self.assertIn(egg.perk_ids[0], self.m.perk_ids)
        self.assertIn(egg.perk_ids[1], self.f.perk_ids)
        self.assertEqual(len(set(egg.perk_ids)), 3)
        visible = response['dragons'][-1]
        self.assertNotIn('perk_ids', visible)
        self.assertEqual(visible['perks'], [])
        with patch.object(g, 'inherit_tier', side_effect=AssertionError), patch.object(
                g, 'inherit_perks', side_effect=AssertionError):
            self.client.get('/')
            self.client.get('/state/')
            self.assertEqual(self.client.post('/state/', self.data).json()['selected'], egg.pk)
            grow = dict(action='grow', id=egg.pk)
            self.client.post('/state/', grow)
            Dragon.objects.filter(pk=egg.pk).update(ready=timezone.now())
            chick = self.client.post('/state/', grow).json()['dragons'][-1]
            self.assertEqual(chick['stage'], 1)
            self.assertEqual(chick['perks'], [g.perk_info(egg.perk_ids[0])])
            self.assertEqual(self.client.post('/state/', self.data).json()['selected'], egg.pk)
        saved = Dragon.objects.get(pk=egg.pk)
        for field in ('tier', 'perk_ids', 'created_at', 'sex', *g.GENES):
            self.assertEqual(getattr(saved, field), getattr(egg, field))
        self.assertEqual(Dragon.objects.count(), 3)

    def test_attempts_and_atomicity(self):
        for token in ['', 0, 2]:
            self.assertEqual(self.client.post('/state/', dict(self.data, breeding_id=token)).status_code, 400)
        with patch.object(Keeper, 'save', side_effect=ValueError('przerwanie')):
            self.assertEqual(self.client.post('/state/', self.data).status_code, 400)
        self.assertEqual(Dragon.objects.count(), 2)
        first = self.client.post('/state/', self.data).json()
        self.assertEqual(self.client.post('/state/', dict(self.data, name='Inne')).status_code, 400)
        second = self.client.post('/state/', dict(self.data, breeding_id=first['breeding_id'])).json()
        self.assertNotEqual(first['selected'], second['selected'])
        self.assertEqual(Dragon.objects.count(), 4)

    def test_reject_invalid_genes(self):
        for genes in [[], ['strong']*3, ['strong', 'wind', 'unknown']]:
            self.m.perk_ids = genes
            with self.assertRaises(ValueError):
                self.m.save()

    def test_database_guards(self):
        for changes in [dict(tier=0), dict(tier=7), dict(breeding_id=1)]:
            with self.assertRaises(IntegrityError), transaction.atomic():
                Dragon.objects.update(**changes)
