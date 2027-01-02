import re
from pathlib import Path
from xml.etree import ElementTree

from django.test import SimpleTestCase

from .rules import MARKET, RECIPES


class ItemArtTests(SimpleTestCase):
    def test_art_covers_market_items_and_crafted_products(self):
        script = (Path(__file__).parent / 'static' / 'game.js').read_text(encoding='utf-8')
        mapping = dict(re.findall(r"\['([^']+)',\s*'([^']+\.svg)'\]", script))
        expected = set(MARKET) | {recipe['name'] for recipe in RECIPES.values()}

        self.assertEqual(set(mapping), expected)
        self.assertEqual(set(mapping.values()), {f'{name}.svg' for name in (
            'zywica', 'bursztyn', 'krysztal', 'perla', 'obsydian', 'rubin',
            'balsam-lesny', 'esencja-wzrostu', 'talizman-bogactwa',
            'ognisty-pyl', 'lodowa-sol', 'lesny-ekstrakt',
            'mikstura-potegi', 'mikstura-ochrony', 'mikstura-zywotnosci',
            'skora', 'zelazo', 'srebro')} | {
                f'{kind}-{slot}.svg' for kind in ('leather', 'lamellar', 'plate')
                for slot in ('head', 'body', 'wings', 'paws')})

        items_dir = Path(__file__).parent / 'static' / 'items'
        self.assertEqual({path.name for path in items_dir.glob('*.svg')}, set(mapping.values()))
        for filename in mapping.values():
            with self.subTest(filename=filename):
                root = ElementTree.parse(items_dir / filename).getroot()
                self.assertEqual(root.tag, '{http://www.w3.org/2000/svg}svg')