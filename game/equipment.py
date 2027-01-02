SLOTS = {'head': 'Hełm', 'body': 'Korpus', 'wings': 'Skrzydła', 'paws': 'Łapy'}
ARMOR = {}
for kind, label, materials in [
    ('leather', 'skórzana', ['Skóra']),
    ('lamellar', 'lamelowa', ['Skóra', 'Bryłka żelaza']),
    ('plate', 'płytowa', ['Bryłka żelaza', 'Bryłka srebra']),
]:
    for slot, name in SLOTS.items():
        ARMOR[f'{kind}_{slot}'] = dict(name=f'{name} — zbroja {label}', slot=slot,
                                     items=materials, category='workshop',
                                     effect='Element zbroi do założenia w podglądzie smoka.')
