from uuid import uuid4
from datetime import timedelta

from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import User
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from config.asgi import application
from .models import Dragon, Keeper


class Gameplay(TestCase):
    def setUp(self):
        password = 'Test-Dragon!401'
        self.client.post('/register/', dict(username='Ada', password1=password,
                                            password2=password), follow=True)
        self.d = Dragon.objects.get()
        self.d.perk_ids = ["strong", "tracker", "iron"]
        self.d.save()

    def act(self, action, **data):
        return self.client.post('/state/', {'token': str(uuid4()), 'action': action, 'id': self.d.pk, **data})

    def finish(self):
        Dragon.objects.filter(pk=self.d.pk).update(ready=timezone.now())

    def test_lifecycle(self):
        self.assertEqual(self.act('fly', key='las').status_code, 400)
        for stage in range(1, 4):
            self.assertEqual(self.act('grow').status_code, 200)
            self.assertEqual(self.act('grow').status_code, 400)
            self.finish()
            self.assertEqual(self.act('grow').json()['dragons'][0]['stage'], stage)
        self.assertEqual(self.act('join').status_code, 200)
        self.assertEqual(self.act('fly', key='wulkan').status_code, 200)
        self.assertEqual(self.act('collect').status_code, 400)
        self.finish()
        self.client.get('/')
        self.assertGreaterEqual(self.act('collect').json()['gold'], 98)
        self.assertEqual(self.act('collect').status_code, 400)
        Keeper.objects.update(gold=100)
        self.assertEqual(self.act('buy', name='Ignis').json()['gold'], 0)
        self.assertEqual(self.act('buy', name='Ignis').status_code, 400)
        self.assertEqual(Dragon.objects.count(), 2)

    def test_capacity(self):
        self.assertEqual(self.act('expand').status_code, 400)
        Keeper.objects.update(gold=550)
        for name in ['Iris', 'Vega']:
            self.assertEqual(self.act('buy', name=name).status_code, 200)
        keeper = self.d.keeper
        for i in range(5):
            Dragon.egg(keeper, str(i))
        self.assertEqual(self.act('buy', name='Nova').status_code, 400)
        self.assertEqual(self.act('grow').status_code, 200)
        result = self.act('expand').json()
        self.assertEqual((result['capacity'], result['gold']), (9, 100))
        self.assertGreater(result['slot_price'], 250)
        self.assertEqual(self.act('buy', name='Nova').status_code, 200)

    def test_only_team_dragons_can_be_dispatched(self):
        rival = Dragon.egg(Keeper.objects.create(user=User.objects.create_user('Sol')), 'Sol')
        Dragon.objects.update(stage=2, wounds=1)
        Keeper.objects.update(gold=1000)
        for action, data in [('fly', {'key': 'las'}), ('rest', {}),
                             ('train', {'skill': 'fire'}), ('attack', {'target': rival.pk})]:
            with self.subTest(action=action):
                self.assertIn('drużyny', self.act(action, **data).json()['error'])
        arena = f'/arena/{self.d.pk}/'
        self.assertEqual(self.client.get(arena).status_code, 404)
        self.act('join')
        self.assertEqual(self.client.get(arena).json()['rivals'], [])
        self.assertEqual(self.act('attack', target=rival.pk).status_code, 400)
        self.assertEqual(self.act('fly', key='las').status_code, 200)
        self.assertEqual(self.act('leave').status_code, 400)
        self.finish()
        self.assertEqual(self.act('collect').status_code, 200)
        self.assertEqual(self.act('leave').status_code, 200)
        self.assertEqual(self.act('fly', key='las').status_code, 400)

    def test_map(self):
        Dragon.objects.update(team=True, stage=2)
        for key in ['las', 'rzeka', 'gory', 'morze', 'wulkan', 'wyspy']:
            result = self.act('fly', key=key).json()
            self.assertEqual(result['dragons'][0]['destination'], key)
            self.finish()
            self.assertEqual(self.act('collect').status_code, 200)
        self.assertEqual(self.act('fly', key='dolina').status_code, 400)

    def test_health_and_rest(self):
        self.d.team = True
        self.d.stage = 3
        self.d.wounds = self.d.max_hp - 1
        self.d.save()
        self.assertEqual(self.act('fly', key='wyspy').status_code, 400)
        self.d.defense = 10
        self.d.save()
        flight = self.act('fly', key='las').json()['dragons'][0]
        self.assertEqual(flight['hp'], 0)
        self.assertEqual(self.act('rest').status_code, 400)
        self.finish()
        self.assertEqual(self.act('collect').status_code, 200)
        self.assertEqual(self.act('fly', key='las').status_code, 400)
        self.assertTrue(self.act('rest').json()['dragons'][0]['resting'])
        self.assertEqual(self.act('rest').status_code, 400)
        self.finish()
        self.assertEqual(self.act('grow').status_code, 400)
        healed = self.act('rest').json()['dragons'][0]
        self.assertEqual(healed['hp'], healed['max_hp'])
        self.assertFalse(healed['resting'])

    def test_attributes(self):
        from .rules import route
        d = self.d
        d.wounds = 45
        d.stamina = d.defense = d.strength = 3
        before = route(d, 'wyspy')
        hp, seconds = d.max_hp, d.rest_seconds
        d.stamina += 3
        d.defense += 2
        d.speed += 2
        d.strength += 2
        after = route(d, 'wyspy')
        self.assertEqual(d.max_hp, hp + 13)
        self.assertLess(d.rest_seconds, seconds)
        self.assertEqual(after['damage'], before['damage'] - 2)
        self.assertEqual(after['gold'], before['gold'] + 2)
        self.assertLess(after['seconds'], before['seconds'])

    def test_growth(self):
        self.d.perk_ids = ['tracker', 'iron', 'wind']
        self.d.save()
        before = self.client.get('/state/').json()['dragons'][0]
        for stage in range(3):
            self.act('grow')
            self.finish()
            after = self.act('grow').json()['dragons'][0]
            for key in ['strength', 'speed', 'luck', 'defense', 'stamina']:
                self.assertAlmostEqual(after[key], before[key] + 1)
            self.assertEqual(after['max_hp'], before['max_hp'] + 29)
            before = after

    def test_breeding(self):
        Keeper.objects.update(gold=100)
        self.act('buy', name='Orion')
        mother = Dragon.objects.get(sex='F')
        father = Dragon.objects.get(sex='M')
        pair = dict(breeding_id=1, mother=mother.pk, father=father.pk, name='Luna')
        self.assertEqual(self.act('breed', **pair).status_code, 400)
        Dragon.objects.update(team=True, stage=3)
        self.assertEqual(self.act('breed', **dict(pair, father=mother.pk)).status_code, 400)
        Dragon.objects.filter(pk=mother.pk).update(ready=timezone.now())
        self.assertEqual(self.act('breed', **pair).status_code, 400)
        Dragon.objects.update(ready=None)
        result = self.act('breed', **pair).json()
        child = Dragon.objects.get(pk=result['selected'])
        self.assertEqual((child.stage, child.mother, child.father), (0, mother, father))
        for field in ['element', 'strength', 'speed', 'luck', 'defense', 'stamina']:
            possible = [getattr(mother, field), getattr(father, field)]
            if field != 'element':
                possible = [max(1, min(15, value + delta)) for value in possible for delta in (-1, 0, 1)]
            self.assertIn(getattr(child, field), possible)
        self.assertEqual(self.act('breed', **pair).status_code, 200)

    def test_perks(self):
        names = ['Silny', 'Tropiciel', 'Łuski z żelaza']
        current = self.client.get('/state/').json()['dragons'][0]
        self.assertEqual(current['perks'], [])
        self.assertAlmostEqual(current['strength'], self.d.strength * 1.05)
        for stage in range(1, 4):
            growing = self.act('grow').json()['dragons'][0]
            self.assertEqual(growing['perks'], current['perks'])
            for hidden in names[stage-1:]:
                self.assertNotIn(hidden, str(growing))
            self.finish()
            after = self.act('grow').json()['dragons'][0]
            self.assertEqual([p['name'] for p in after['perks']], names[:stage])
            self.assertAlmostEqual(after['strength'], current['strength'] + (4 if stage == 1 else 1))
            self.assertEqual(after['routes'][0]['gold'], current['routes'][0]['gold'] + [4, 9, 1][stage-1])
            self.assertEqual(after['routes'][-1]['damage'], current['routes'][-1]['damage'] - (4 if stage == 3 else 1))
            current = after

    def test_release(self):
        keeper = self.d.keeper
        keeper.capacity = 3
        keeper.save()
        self.assertEqual(self.act('release').status_code, 400)
        Dragon.objects.update(team=True, stage=3, sex='F')
        self.assertEqual(self.act('release').status_code, 400)
        father = Dragon.egg(keeper, 'Orion', sex='M')
        father.stage = 3
        father.save()
        pair = dict(breeding_id=1, mother=self.d.pk, father=father.pk, name='Luna')
        child = self.act('breed', **pair).json()['selected']
        self.assertEqual(self.act('breed', **dict(pair, breeding_id=2)).status_code, 400)
        self.act('fly', key='las')
        self.finish()
        self.assertEqual(self.act('release').status_code, 400)
        self.act('collect')
        result = self.act('release').json()
        self.assertEqual([x['id'] for x in result['dragons']], [father.pk, child])
        self.assertEqual(result['dragons'][1]['former_parents'][0]['id'], self.d.pk)
        self.assertEqual(self.act('release').status_code, 400)
        self.assertEqual(self.act('fly', key='las').status_code, 400)
        self.assertEqual(self.act('breed', **dict(pair, breeding_id=2)).status_code, 400)
        self.assertEqual(self.act('grow', id=child).status_code, 200)

    def test_reports(self):
        from .models import ExpeditionReport
        Dragon.objects.update(team=True, stage=2)
        self.act('fly', key='las')
        self.assertNotContains(self.client.get('/reports/'), 'Szmaragdowy Las')
        self.finish()
        result = self.act('collect').json()
        self.assertEqual(self.act('collect').status_code, 400)
        report = ExpeditionReport.objects.get()
        self.assertEqual(report.gold, result['gold'])
        self.assertEqual(report.quantity, sum(report.loot.values()))
        self.assertEqual(report.loot, result['inventory'])
        self.assertIsNotNone(report.started)
        self.assertIsNotNone(report.collected)
        Dragon.egg(self.d.keeper, 'B')
        self.act('release')
        history = self.client.get('/reports/', {'dragon': self.d.pk, 'location': 'Szmaragdowy Las'})
        self.assertContains(history, 'Astra')
        self.assertContains(history, f'+{report.gold} złota')
        self.assertEqual(self.client.get('/reports/?location=Inna').context['page'].paginator.count, 0)
        self.client.force_login(User.objects.create_user('Eva'))
        self.assertNotContains(self.client.get('/reports/', {'dragon': self.d.pk}), 'Astra')
        self.client.logout()
        self.assertEqual(self.client.get('/reports/').status_code, 302)

    def test_inventory_crafting_and_use_tokens(self):
        Keeper.objects.update(inventory={'Ognisty pył': 2, 'Rubin': 2})
        token = str(uuid4())
        data = dict(action='craft', key='might', token=token)
        for _ in range(2):
            self.assertEqual(self.client.post('/state/', data).status_code, 200)
        self.assertEqual(Keeper.objects.get().inventory['Mikstura potęgi'], 1)
        self.d.refresh_from_db()
        self.assertEqual(self.d.potions, {})
        self.assertEqual(self.act('use_item', key='might').status_code, 400)
        Dragon.objects.update(stage=1)
        other = Keeper.objects.create(user=User.objects.create_user('Other'))
        foreign = Dragon.egg(other, 'Obcy')
        self.assertEqual(self.act('use_item', key='might', id=foreign.pk).status_code, 400)
        data = dict(action='use_item', key='might', id=self.d.pk, token=str(uuid4()))
        for _ in range(2):
            self.assertEqual(self.client.post('/state/', data).status_code, 200)
        self.assertNotIn('Mikstura potęgi', Keeper.objects.get(pk=self.d.keeper_id).inventory)
        self.d.refresh_from_db()
        self.assertGreater(self.d.potions['might'], timezone.now().timestamp())
        self.assertEqual(self.act('use_item', key='might').status_code, 400)

    def test_workshop(self):
        from .models import ExpeditionReport
        inventory = {'Żywica': 2, 'Bursztyn': 1, 'Kryształ': 1, 'Perła': 1,
                     'Obsydian': 2, 'Rubin': 2}
        Keeper.objects.update(inventory=inventory)
        self.assertEqual(self.act('craft', key='growth').status_code, 200)
        self.assertEqual(Keeper.objects.get().inventory['Esencja wzrostu'], 1)
        self.assertEqual(self.act('use_item', key='growth').status_code, 400)
        self.act('grow')
        self.assertEqual(self.act('use_item', key='growth').status_code, 200)
        self.assertEqual(self.act('grow').json()['dragons'][0]['stage'], 1)
        self.act('join')
        self.assertEqual(self.act('craft', key='heal').status_code, 200)
        self.assertEqual(self.act('use_item', key='heal').status_code, 400)
        Dragon.objects.update(wounds=20)
        healed = self.act('use_item', key='heal').json()
        d = healed['dragons'][0]
        self.assertEqual(d['hp'], d['max_hp'])
        self.assertEqual(healed['inventory'], {'Żywica': 1, 'Obsydian': 2, 'Rubin': 2})
        Dragon.objects.update(wounds=1)
        self.assertEqual(self.act('craft', key='heal').status_code, 400)
        self.assertEqual(Keeper.objects.get().inventory['Żywica'], 1)
        base = d['routes'][0]['gold']
        self.assertEqual(self.act('craft', key='charm').status_code, 200)
        boosted = self.act('use_item', key='charm').json()
        self.assertEqual(boosted['dragons'][0]['routes'][0]['gold'], base + 100)
        self.assertEqual(self.act('use_item', key='charm').status_code, 400)
        self.act('fly', key='las')
        self.finish()
        result = self.act('collect').json()
        self.assertTrue(base + 100 <= result['gold'] <= base + 110)
        self.assertEqual(ExpeditionReport.objects.get().gold, result['gold'])
        self.assertFalse(result['dragons'][0]['gold_charm'])
        self.assertEqual(result['knowledge']['las'], 5)
        self.assertEqual(result['dragons'][0]['routes'][0]['gold'], (base*105+50)//100)

    def test_merchant_sale_is_unavailable(self):
        Keeper.objects.update(inventory={'Rubin': 1, 'Perła': 2})
        before = Keeper.objects.get().gold
        for data in ({}, {'token': str(uuid4())}):
            response = self.client.post('/state/', {
                'action': 'sell', 'item': 'Rubin', 'id': self.d.pk, **data,
            })
            self.assertEqual(response.status_code, 400)
        keeper = Keeper.objects.get()
        self.assertEqual(keeper.gold, before)
        self.assertEqual(keeper.inventory, {'Rubin': 1, 'Perła': 2})
        self.assertNotContains(self.client.get('/'), 'merchantSales')

    def test_combat_training(self):
        self.assertEqual(self.act('train', skill='attack').status_code, 400)
        Dragon.objects.update(team=True, stage=2)
        self.assertEqual(self.act('train', skill='attack').status_code, 400)
        from .arena import SKILLS, TRAINING
        Keeper.objects.update(gold=sum(TRAINING)*len(SKILLS))
        before = self.client.get('/state/').json()['dragons'][0]
        self.assertEqual(self.act('train', skill='speed').status_code, 400)
        for skill in before['combat']:
            value = before['combat'][skill]
            for level in range(1, len(TRAINING)+1):
                result = self.act('train', skill=skill).json()
                d = result['dragons'][0]
                self.assertEqual(d['levels'][skill], level)
                self.assertGreater(d['combat'][skill], value)
                value = d['combat'][skill]
                self.assertEqual(d['routes'], before['routes'])
                self.assertEqual(d['max_hp'], before['max_hp'])
        self.assertEqual(Keeper.objects.get().gold, 0)
        self.assertEqual(self.act('train', skill='attack').status_code, 400)
        self.act('grow')
        self.finish()
        grown = self.act('grow').json()['dragons'][0]
        self.assertEqual(grown['combat'], d['combat'])
        self.assertGreater(grown['speed'], d['speed'])

    def test_arena(self):
        from .models import Duel
        from unittest.mock import patch
        rival = Dragon.egg(Keeper.objects.create(user=User.objects.create_user('Bob')), 'Luna')
        second = Dragon.egg(self.d.keeper, 'Echo')
        self.assertEqual(self.act('attack', target=rival.pk).status_code, 400)
        Dragon.objects.update(team=True, stage=2, wounds=20)
        self.assertEqual(self.act('attack', target=second.pk).status_code, 400)
        self.assertEqual(self.client.get(f'/arena/{rival.pk}/').status_code, 404)
        start = timezone.now()
        with patch('game.views.timezone.now', return_value=start), self.captureOnCommitCallbacks(execute=True):
            result = self.act('attack', target=rival.pk).json()
        self.assertTrue(result['battles'][0]['attacking'])
        self.assertEqual(result['battles'][0]['rounds'][-1][-1]['remaining'], 0)
        match = Duel.objects.get()
        self.assertEqual((match.winner.fame, match.loser.fame), (6, 0))
        self.assertEqual(match.fame_lost, 0)
        self.d.refresh_from_db()
        self.assertEqual(self.d.wounds, 20)
        self.assertEqual(self.d.next_attack, start + timedelta(hours=1))
        self.client.force_login(rival.keeper.user)
        mine = self.client.get('/state/').json()['battles'][0]
        self.assertFalse(mine['attacking'])
        self.assertNotEqual(mine['won'], result['battles'][0]['won'])
        self.assertEqual(self.act('attack', id=rival.pk, target=self.d.pk).status_code, 200)
        self.client.force_login(self.d.keeper.user)
        self.assertEqual(self.act('attack', id=second.pk, target=rival.pk).status_code, 200)
        with patch('game.views.timezone.now', return_value=start+timedelta(seconds=3599)):
            self.assertEqual(self.act('attack', target=rival.pk).status_code, 400)
        with patch('game.views.timezone.now', return_value=start+timedelta(hours=1)):
            self.assertEqual(self.act('attack', target=rival.pk).status_code, 200)
        self.assertEqual(Duel.objects.count(), 4)
        self.client.force_login(User.objects.create_user('Chris'))
        self.client.get('/')
        self.assertEqual(self.client.get('/state/').json()['battles'], [])

    def test_fame_collection(self):
        from .models import ExpeditionReport
        self.assertEqual(self.d.fame, 0)
        Dragon.objects.update(team=True, stage=1)
        self.act('fly', key='las')
        self.finish()
        result = self.act('collect').json()
        self.assertEqual(result['dragons'][0]['fame'], 1)
        self.assertEqual(ExpeditionReport.objects.get().fame, 1)
        self.assertEqual(self.act('collect').status_code, 400)
        self.d.refresh_from_db()
        self.assertEqual(self.d.fame, 1)

    def test_fame_matching(self):
        from .arena import fame_stake
        from .models import Duel
        self.assertEqual(fame_stake(10, 10), 6)
        self.assertLess(fame_stake(100, 0), 6)
        self.assertGreater(fame_stake(0, 100), 6)
        Dragon.objects.update(team=True, stage=2, fame=80)
        for name, points in [('Far', 20), ('Close', 83), ('Later', 77), ('Mid', 70), ('Near', 95), ('Last', 105)]:
            k = Keeper.objects.create(user=User.objects.create_user(name))
            other = Dragon.egg(k, name)
            other.team = True
            other.stage = 1
            other.fame = points
            other.save()
        rivals = self.client.get(f'/arena/{self.d.pk}/').json()['rivals']
        self.assertEqual([r['name'] for r in rivals], ['Close', 'Later', 'Mid', 'Near', 'Last'])
        self.assertEqual(self.act('attack', target=Dragon.objects.get(name='Far').pk).status_code, 400)
        self.assertEqual(self.act('attack', target=rivals[0]['id']).status_code, 200)
        match = Duel.objects.get()
        self.assertEqual({match.winner.name, match.loser.name}, {'Astra', 'Close'})
        self.assertEqual(match.winner.fame + match.loser.fame, 163)
        self.assertEqual(match.fame_gained, match.fame_lost)

    def test_ranking(self):
        k = self.d.keeper
        for name in ['One', 'Two', 'Gone', 'Egg']:
            Dragon.egg(k, name)
        Dragon.objects.exclude(name='Egg').update(stage=1)
        Dragon.objects.filter(name__in=['One', 'Two']).update(fame=12)
        Dragon.objects.filter(name='Gone').update(released=True, fame=100)
        page = self.client.get('/ranking/').context['page']
        self.assertEqual([(d.name, d.place) for d in page], [('One', 1), ('Two', 1), ('Astra', 3)])

    def test_region_knowledge(self):
        from .models import ExpeditionReport
        from .rules import route
        from unittest.mock import patch
        scout = Dragon.egg(self.d.keeper, 'Echo')
        Dragon.objects.update(team=True, stage=3)
        self.d.refresh_from_db()
        base = route(self.d, 'las')['gold']
        for n in range(21):
            self.assertEqual(self.act('fly', key='las').status_code, 200)
            self.finish()
            with patch('game.rules.random.randint', return_value=1):
                result = self.act('collect').json()
            report = ExpeditionReport.objects.latest('id')
            self.assertEqual(report.bonus_percent, n*5)
            self.assertEqual(report.gold, ((base+1)*(100+n*5)+50)//100)
            self.assertEqual(result['knowledge']['las'], min(100,(n+1)*5))
            self.assertEqual(result['knowledge']['rzeka'], 0)
        self.assertEqual(report.gold, 2*(base+1))
        self.assertEqual(result['dragons'][0]['routes'][0]['max_gold'], 2*(base+10))
        self.act('release')
        self.assertEqual(self.client.get('/state/').json()['knowledge']['las'], 100)
        self.act('fly', id=scout.pk, key='las')
        self.assertEqual(ExpeditionReport.objects.get(collected=None).bonus_percent, 100)
        self.client.force_login(User.objects.create_user('NewPlayer'))
        self.client.get('/')
        self.assertEqual(self.client.get('/state/').json()['knowledge']['las'], 0)

    def test_owner(self):
        self.client.force_login(User.objects.create_user('Bob'))
        self.client.get('/')
        self.assertEqual(self.act('grow').status_code, 400)


class EventsTest(TransactionTestCase):
    def setUp(self):
        user = User.objects.create_user('Ada')
        self.client.force_login(user)
        self.client.get('/')
        Dragon.objects.update(ready=timezone.now()+timedelta(seconds=.15))
        self.cookie = self.client.cookies['sessionid'].OutputString().split(';')[0].encode()

    async def test_socket(self):
        headers = [(b'origin', b'http://localhost')]
        anon = WebsocketCommunicator(application, '/ws/events/', headers=headers)
        self.assertFalse((await anon.connect())[0])
        await anon.disconnect()
        ws = WebsocketCommunicator(application, '/ws/events/',
                                   headers=headers+[(b'cookie', self.cookie)])
        self.assertTrue((await ws.connect())[0])
        self.assertEqual((await ws.receive_json_from())['type'], 'refresh')
        self.assertEqual((await ws.receive_json_from())['type'], 'ready')
        await ws.disconnect()
