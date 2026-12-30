from datetime import datetime, time, timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from game.item_exchange import trade_items
from game.models import ItemOrder, ItemOrderEvent, Keeper
from game.rules import MARKET


ACCOUNTS = {
    'symulacja_gieldy_kupujacy_1': ('Kupujący I', 'buyer'),
    'symulacja_gieldy_kupujacy_2': ('Kupujący II', 'buyer'),
    'symulacja_gieldy_sprzedajacy_1': ('Sprzedający I', 'seller'),
    'symulacja_gieldy_sprzedajacy_2': ('Sprzedający II', 'seller'),
}
SIMULATION_MARKER = 'Symulacja giełdy'
INITIAL_GOLD = 1_000_000
INITIAL_QUANTITY = 1_000


class Command(BaseCommand):
    help = 'Dodaje lokalne oferty i przykładową historię giełdy przedmiotów.'

    def handle(self, *args, **options):
        now = timezone.now()
        with transaction.atomic():
            users = list(User.objects.filter(username__in=ACCOUNTS))
            if users:
                if self._is_seeded(users):
                    self.stdout.write('Symulowana giełda jest już przygotowana.')
                    return
                names = ', '.join(user.username for user in users)
                raise CommandError(f'Nie można utworzyć kont symulacyjnych: zajęte nazwy użytkowników: {names}.')

            keepers = {}
            for username, (label, role) in ACCOUNTS.items():
                user = User(username=username, first_name=SIMULATION_MARKER, last_name=label,
                            is_active=False)
                user.set_unusable_password()
                user.save()
                inventory = {item: INITIAL_QUANTITY for item in MARKET} if role == 'seller' else {}
                keepers[username] = Keeper.objects.create(
                    user=user, gold=INITIAL_GOLD, inventory=inventory)

            self._create_history(keepers, now)
            self._create_open_orders(keepers, now)

        self.stdout.write(self.style.SUCCESS('Dodano przykładowe oferty i historię giełdy.'))

    @staticmethod
    def _is_seeded(users):
        if len(users) != len(ACCOUNTS) or {user.username for user in users} != set(ACCOUNTS):
            return False
        return all(user.first_name == SIMULATION_MARKER and not user.is_active
                   and not user.has_usable_password() and Keeper.objects.filter(user=user).exists()
                   for user in users)

    @staticmethod
    def _submit(keeper, action, now, **data):
        trade_items(keeper, {'action': action, **{key: str(value) for key, value in data.items()}}, now)

    def _create_history(self, keepers, now):
        buyer = keepers['symulacja_gieldy_kupujacy_1']
        seller = keepers['symulacja_gieldy_sprzedajacy_1']
        current_tz = timezone.get_current_timezone()
        today = timezone.localdate(now)

        for item_index, (item, base_price) in enumerate(MARKET.items()):
            for days_ago in range(1, 7):
                quantity = 1 + (item_index + days_ago) % 3
                price = max(1, base_price + ((item_index + days_ago) % 5) - 2)
                self._submit(buyer, 'item_list', now, item=item, side='buy',
                             price=price, quantity=quantity)
                order = ItemOrder.objects.filter(owner=buyer, item=item, side='buy').latest('pk')
                self._submit(seller, 'item_fill', now, order=order.pk, quantity=quantity)

                day = today - timedelta(days=days_ago)
                occurred = timezone.make_aware(datetime.combine(day, time(12)), current_tz)
                ItemOrderEvent.objects.filter(order=order, kind='filled').update(occurred=occurred)

    def _create_open_orders(self, keepers, now):
        buyers = [keepers['symulacja_gieldy_kupujacy_1'],
                  keepers['symulacja_gieldy_kupujacy_2']]
        sellers = [keepers['symulacja_gieldy_sprzedajacy_1'],
                   keepers['symulacja_gieldy_sprzedajacy_2']]

        for item, base_price in MARKET.items():
            for index, buyer in enumerate(buyers, start=1):
                self._submit(buyer, 'item_list', now, item=item, side='buy',
                             price=max(1, base_price - index), quantity=10)
            for index, seller in enumerate(sellers, start=1):
                self._submit(seller, 'item_list', now, item=item, side='sell',
                             price=base_price + 2 * index, quantity=10)