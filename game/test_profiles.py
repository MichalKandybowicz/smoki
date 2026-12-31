from django.contrib.auth.models import User
from django.test import Client, TestCase

from .models import Dragon, Keeper


class ProfileTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='Opiekun', password='test-password')
        self.keeper = Keeper.objects.create(user=self.user)
        self.other = User.objects.create_user(username='Gość')
        self.url = f'/players/{self.user.pk}/?fragment=1'
        self.client.force_login(self.user)

    def test_owner_can_save_clear_and_display_plain_text(self):
        text = '<script>alert(1)</script>\nMoje smoki'
        self.assertRedirects(self.client.post(self.url, {'description': text}), self.url)
        self.assertContains(self.client.get(self.url), '&lt;script&gt;')
        self.keeper.refresh_from_db()
        self.assertEqual(self.keeper.description, text)
        self.client.post(self.url, {'description': ''})
        self.keeper.refresh_from_db()
        self.assertEqual(self.keeper.description, '')

    def test_length_boundary(self):
        self.assertEqual(self.client.post(self.url, {'description': 'a' * 2000}).status_code, 302)
        response = self.client.post(self.url, {'description': 'b' * 2001})
        self.assertContains(response, 'Opis może mieć maksymalnie 2000 znaków.', status_code=400)
        self.keeper.refresh_from_db()
        self.assertEqual(self.keeper.description, 'a' * 2000)

    def test_other_player_can_read_but_not_edit(self):
        self.client.force_login(self.other)
        self.assertContains(self.client.get(self.url), 'Opiekun')
        self.assertNotContains(self.client.get(self.url), 'Edytuj opis')
        self.assertEqual(self.client.post(self.url, {'description': 'Zmiana'}).status_code, 403)
        self.keeper.refresh_from_db()
        self.assertEqual(self.keeper.description, '')

    def test_authentication_missing_profile_and_methods(self):
        self.assertEqual(self.client.get('/players/999999/').status_code, 404)
        self.assertEqual(self.client.delete(self.url).status_code, 405)
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_csrf_required(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(self.url, {'description': 'Zmiana'}).status_code, 403)

    def test_profile_shows_only_owners_team(self):
        member = Dragon.egg(self.keeper, 'Drużynowy')
        Dragon.objects.filter(pk=member.pk).update(team=True, stage=2, fame=123)
        for name, changes in (
            ('Rezerwowy', {'stage': 3}),
            ('Uwolniony', {'stage': 3, 'team': True, 'released': True}),
            ('Na sprzedaż', {'stage': 3, 'team': True, 'listed': True}),
            ('Jajo', {'team': True}),
        ):
            dragon = Dragon.egg(self.keeper, name)
            Dragon.objects.filter(pk=dragon.pk).update(**changes)
        other_keeper = Keeper.objects.create(user=self.other)
        stranger = Dragon.egg(other_keeper, 'Obcy smok')
        Dragon.objects.filter(pk=stranger.pk).update(team=True, stage=3)
        for viewer in (self.user, self.other):
            self.client.force_login(viewer)
            response = self.client.get(self.url)
            self.assertContains(response, 'Drużynowy')
            self.assertContains(response, f'data-dragon-dialog="teamDragon{member.pk}"')
            self.assertContains(response, f'id="teamDragon{member.pk}"')
            self.assertContains(response, '<use href="#wingIcon"/>')
            self.assertContains(response, 'Wytrzymałość')
            self.assertContains(response, 'HP areny')
            self.assertContains(response, 'Młody smok')
            self.assertContains(response, '123 ★')
            for name in ('Rezerwowy', 'Uwolniony', 'Na sprzedaż', 'Jajo', 'Obcy smok'):
                self.assertNotContains(response, name)

    def test_empty_team(self):
        self.assertContains(self.client.get(self.url), 'Ten gracz nie ma jeszcze smoków w drużynie.')

    def test_direct_profile_link_opens_game(self):
        self.assertRedirects(self.client.get(f'/players/{self.user.pk}/'),
                             f'/#profil/{self.user.pk}', fetch_redirect_response=False)
        response = self.client.get('/')
        self.assertContains(response, 'id="playerProfilePanel"')
        self.assertContains(response, 'id="menuToggle"')
        self.assertContains(response, f'/#profil/{self.user.pk}')
