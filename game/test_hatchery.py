from uuid import uuid4
from django.test import TestCase
from django.contrib.auth.models import User
from django.utils import timezone
from .models import Keeper, Dragon


class HatcheryTests(TestCase):
    def setUp(self):
        user = User.objects.create_user('hatchery')
        self.client.force_login(user)
        self.keeper = Keeper.objects.create(user=user, gold=67000)

    def act(self, action, **data):
        return self.client.post('/state/', dict(action=action, token=str(uuid4()), **data))

    def test_limit_and_release(self):
        eggs = [Dragon.egg(self.keeper, str(i)) for i in range(3)]
        for egg in eggs[:2]:
            self.assertEqual(self.act('grow', id=egg.pk).status_code, 200)
        self.assertEqual(self.act('grow', id=eggs[2].pk).status_code, 400)
        Dragon.objects.filter(pk=eggs[0].pk).update(ready=timezone.now())
        self.assertEqual(self.act('grow', id=eggs[2].pk).status_code, 400)
        self.assertEqual(self.act('grow', id=eggs[0].pk).status_code, 200)
        self.assertEqual(self.act('grow', id=eggs[2].pk).status_code, 200)

    def test_prices_limit_and_retry(self):
        balance = 67000
        for slots, price in enumerate((1000, 4000, 12000, 50000), 3):
            data = dict(action='expand_hatchery', token=str(uuid4()))
            result = self.client.post('/state/', data).json()
            balance -= price
            self.assertEqual((result['gold'], result['hatchery_slots']), (balance, slots))
            self.assertEqual(self.client.post('/state/', data).json()['gold'], balance)
        self.assertEqual(self.act('expand_hatchery').status_code, 400)

    def test_insufficient_gold_and_missing_token(self):
        Keeper.objects.filter(pk=self.keeper.pk).update(gold=999)
        self.assertEqual(self.act('expand_hatchery').status_code, 400)
        self.assertEqual(self.client.post('/state/', dict(action='expand_hatchery')).status_code, 400)
        self.keeper.refresh_from_db()
        self.assertEqual((self.keeper.gold, self.keeper.hatchery_slots), (999, 2))
