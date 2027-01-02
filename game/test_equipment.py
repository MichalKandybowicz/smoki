from django.test import TestCase
from django.utils import timezone
from .models import Keeper, Dragon
from django.contrib.auth.models import User
from .rules import craft, play


class EquipmentTests(TestCase):
    def setUp(self):
        self.keeper = Keeper.objects.create(user=User.objects.create_user('armorer'), inventory={'Skóra': 1})
        self.dragon = Dragon.egg(self.keeper, 'Astra')
        self.dragon.stage = 1
        self.dragon.save()

    def equip(self, key):
        return play(self.keeper, dict(action='equip', id=self.dragon.pk, slot='head', key=key), timezone.now())

    def test_craft_equip_remove(self):
        craft(self.keeper, self.dragon, 'leather_head', timezone.now())
        self.equip('leather_head')
        self.equip('leather_head')
        self.dragon.refresh_from_db()
        self.assertEqual(self.dragon.equipment, {'head': 'leather_head'})
        self.assertEqual(self.keeper.inventory, {})
        self.equip('')
        self.assertEqual(sum(self.keeper.inventory.values()), 1)

    def test_invalid_equipment(self):
        for key in ['missing', 'leather_body', 'plate_head']:
            with self.assertRaises(ValueError):
                self.equip(key)
        self.dragon.stage = 0
        self.dragon.save()
        with self.assertRaises(ValueError):
            self.equip('')
