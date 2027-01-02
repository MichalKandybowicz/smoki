from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from .models import Dragon, Keeper, Notification


class NotificationTests(TestCase):
    def setUp(self):
        self.keeper = Keeper.objects.create(user=User.objects.create_user('Ada'))
        self.client.force_login(self.keeper.user)
        self.dragon = Dragon.egg(self.keeper, 'Nova')

    def inbox(self, action=None, **data):
        if action:
            response = self.client.post('/state/', {'action': action, 'id': self.dragon.pk, **data})
        else:
            response = self.client.get('/state/')
        self.assertEqual(response.status_code, 200)
        return response.json()['notifications']

    def test_growth_history(self):
        self.assertEqual(self.inbox('grow')['unread'], 0)
        for stage in range(3):
            if stage:
                self.inbox('grow')
            Dragon.objects.update(ready=timezone.now())
            ready = self.inbox()
            self.assertEqual(ready['unread'], 1)
            latest = ready['latest'][0]
            self.assertEqual(latest['kind'], 'growth' if stage else 'egg')
            self.assertEqual(self.inbox(), ready)
            empty = {'unread': 0, 'latest': []}
            self.assertEqual(self.inbox('seen', id=latest['id']), empty)
            self.assertFalse(Notification.objects.exists())
            self.assertEqual(self.inbox(), empty)
            self.dragon.refresh_from_db()
            self.assertEqual(self.dragon.stage, stage + 1)
            self.assertIsNone(self.dragon.ready)

    def test_return_and_rest_without_refresh(self):
        Dragon.objects.update(team=True, stage=3)
        self.assertEqual(self.inbox('fly', key='las')['unread'], 0)
        returned = timezone.now() - timedelta(minutes=10)
        Dragon.objects.update(ready=returned)
        flight = self.inbox('collect')['latest'][0]
        self.assertEqual(flight['kind'], 'flight')
        self.assertIn('Szmaragdowy Las', flight['detail'])
        self.assertIn('złota', flight['detail'])
        self.assertEqual(self.keeper.notifications.get().occurred, returned)
        self.inbox('rest')
        Dragon.objects.update(ready=timezone.now())
        notices = self.inbox('rest')
        self.assertEqual(notices['unread'], 2)
        self.assertEqual(notices['latest'][0]['kind'], 'rest')
        self.assertEqual(self.inbox('seen', id=flight['id'])['unread'], 1)
        self.assertEqual(self.inbox('seen', id='all')['unread'], 0)
        self.assertEqual(self.inbox()['latest'], [])
        self.assertFalse(Notification.objects.exists())

    def test_clear_pending_and_collect(self):
        Dragon.objects.update(team=True, stage=3)
        self.inbox('fly', key='las')
        Dragon.objects.update(ready=timezone.now())
        self.assertEqual(self.inbox()['unread'], 1)
        self.inbox('seen', id='all')
        self.assertFalse(Notification.objects.exists())
        self.assertEqual(self.inbox()['latest'], [])
        self.assertEqual(self.inbox()['latest'], [])
        self.dragon.refresh_from_db()
        self.assertIsNone(self.dragon.ready)
        self.assertGreater(self.dragon.expeditionreport_set.get().gold, 0)
        self.inbox('fly', key='las')
        Dragon.objects.update(ready=timezone.now())
        self.assertEqual(self.inbox()['unread'], 1)

    def test_duel_privacy_and_read_status(self):
        other = Keeper.objects.create(user=User.objects.create_user('Bob'))
        rival = Dragon.egg(other, 'Sol')
        Dragon.objects.update(team=True, stage=3)
        attack = self.inbox('attack', target=rival.pk)['latest'][0]
        self.assertIn('Atak', attack['title'])
        defense = other.notifications.get()
        self.assertIn('Obrona', defense.title)
        self.assertNotEqual('Wygrana' in attack['title'], 'Wygrana' in defense.title)
        self.assertEqual(self.inbox('seen', id=defense.id)['unread'], 1)
        self.inbox('seen', id='all')
        self.client.force_login(other.user)
        notices = self.inbox()
        self.assertEqual(notices['unread'], 1)
        self.assertEqual([n['id'] for n in notices['latest']], [defense.id])
        self.assertEqual(Notification.objects.count(), 1)
