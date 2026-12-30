from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase

from .arena import combat_stats, train, training_cost
from .models import Dragon, Keeper


class StatDevelopmentTests(TestCase):
    def setUp(self):
        self.keeper = Keeper.objects.create(user=User.objects.create(username='stats'), gold=100000)

    def test_initial_range_distribution(self):
        values = [a + b for a in range(1, 9) for b in range(8)]
        self.assertEqual((min(values), max(values)), (1, 15))
        self.assertEqual(values.count(8), 8 * values.count(1))
        with patch('game.models.random.randint', side_effect=[1, 0] * 5):
            dragon = Dragon.egg(self.keeper, 'Minimum')
        self.assertEqual([getattr(dragon, key) for key in ('strength', 'speed', 'luck', 'defense', 'stamina')], [1] * 5)

    def test_inheritance_mutation_and_fresh_training(self):
        mother = Dragon.egg(self.keeper, 'Matka')
        father = Dragon.egg(self.keeper, 'Ojciec')
        mother.strength = 15
        mother.combat_base = {'attack': 20}
        mother.combat = {'attack': 100}
        for mutation in (-1, 0, 1):
            def choose(pool):
                return mutation if pool == [-1, 0, 0, 1] else pool[0]
            with patch('game.models.random.choice', side_effect=choose):
                child = Dragon.offspring(self.keeper, 'Potomek', mother, father, mutation + 2)
            self.assertEqual(child.strength, min(15, 15 + mutation))
            self.assertEqual(child.combat_base['attack'], 20 + mutation)
            self.assertEqual(child.combat, {})

    def test_training_above_ten(self):
        dragon = Dragon.egg(self.keeper, 'Trening')
        dragon.stage = 3
        for level in (10, 1000):
            dragon.combat = {'attack': level}
            self.keeper.gold = training_cost(level)
            before = combat_stats(dragon)['attack']
            train(dragon, self.keeper, 'attack')
            self.assertEqual(dragon.combat['attack'], level + 1)
            self.assertEqual(combat_stats(dragon)['attack'], before + 2)
            self.assertEqual(self.keeper.gold, 0)
            with self.assertRaises(ValueError):
                train(dragon, self.keeper, 'attack')
