from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from .activities import process_ready
from .models import Dragon, Keeper
from .rules import play


class ActivityTests(TestCase):
    def setUp(self):
        self.keeper = Keeper.objects.create(user=User.objects.create_user('timer'))
        self.dragon = Dragon.egg(self.keeper, 'Nova')
        self.client.force_login(self.keeper.user)

    def test_offline_flight_once_and_private_report(self):
        self.dragon.stage = 3
        self.dragon.team = True
        self.dragon.save()
        play(self.keeper, {'action': 'fly', 'id': self.dragon.pk, 'key': 'las'}, timezone.now()-timedelta(days=1))
        self.assertEqual(process_ready(), 1)
        self.keeper.refresh_from_db()
        gold = self.keeper.gold
        report = self.dragon.expeditionreport_set.get()
        self.assertEqual(report.collected, report.returned)
        self.assertEqual(self.keeper.notifications.get().report_id, report.pk)
        self.assertEqual(process_ready(), 0)
        self.keeper.refresh_from_db()
        self.assertEqual(self.keeper.gold, gold)
        self.assertContains(self.client.get(f'/reports/?report={report.pk}'), 'Nova')
        other = User.objects.create_user('other')
        Keeper.objects.create(user=other)
        self.client.force_login(other)
        self.assertNotContains(self.client.get(f'/reports/?report={report.pk}'), 'Nova')

    def test_growth_future_and_http_completion(self):
        self.dragon.ready = timezone.now()+timedelta(days=1)
        self.dragon.save()
        self.assertEqual(process_ready(), 0)
        self.dragon.ready = timezone.now()-timedelta(seconds=1)
        self.dragon.save()
        self.assertEqual(self.client.get('/state/').status_code, 200)
        self.dragon.refresh_from_db()
        self.assertEqual(self.dragon.stage, 1)
        self.assertIsNone(self.dragon.ready)
        self.assertEqual(process_ready(), 0)

    def test_rest_completion(self):
        self.dragon.stage = 3
        self.dragon.resting = True
        self.dragon.wounds = 5
        self.dragon.ready = timezone.now()
        self.dragon.save()
        self.assertEqual(process_ready(), 1)
        self.dragon.refresh_from_db()
        self.assertFalse(self.dragon.resting)
        self.assertEqual(self.dragon.wounds, 0)
