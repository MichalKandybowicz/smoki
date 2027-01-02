import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from game.activities import process_ready


class Command(BaseCommand):
    help = 'Automatycznie kończy wyprawy, odpoczynek, inkubację i wzrost.'

    def add_arguments(self, parser):
        parser.add_argument('--once', action='store_true', help='Przetwórz zaległe zdarzenia i zakończ.')

    def handle(self, *args, **options):
        try:
            while True:
                close_old_connections()
                count = process_ready()
                if count:
                    self.stdout.write(f'Zakończono zdarzenia: {count}')
                if options['once']:
                    return
                time.sleep(1)
        except KeyboardInterrupt:
            return
