import math
import random

from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone

from . import genetics


class Keeper(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    description = models.TextField(max_length=2000, blank=True, default='')
    breeding_sequence = models.PositiveBigIntegerField(default=1)
    hatchery_slots = models.PositiveSmallIntegerField(default=2)
    capacity = models.PositiveIntegerField(default=8)
    gold = models.PositiveIntegerField(default=0)
    inventory = models.JSONField(default=dict)


# Kept for historical migration 0005 only.
HIDDEN_PERKS = ('Tropiciel', 'Łuski z żelaza', 'Wiatr w skrzydłach', 'Rezonans')


def roll_perks():
    return random.sample(HIDDEN_PERKS, 2)


def random_sex():
    return random.choice(['F', 'M'])


class Dragon(models.Model):
    team = models.BooleanField(default=False)
    listed = models.BooleanField(default=False)
    sex = models.CharField(max_length=1, choices=[('F', 'Samica'), ('M', 'Samiec')], default=random_sex)
    mother = models.ForeignKey('self', null=True, on_delete=models.SET_NULL, related_name='maternal_children')
    father = models.ForeignKey('self', null=True, on_delete=models.SET_NULL, related_name='paternal_children')
    keeper = models.ForeignKey(Keeper, on_delete=models.CASCADE)
    name = models.CharField(max_length=24)
    element = models.CharField(max_length=16)
    tier = models.PositiveSmallIntegerField(default=genetics.BASE_TIER)
    created_at = models.DateTimeField(default=timezone.now, null=True, editable=False)
    breeding_id = models.PositiveBigIntegerField(null=True, editable=False)
    perk_ids = models.JSONField(default=genetics.initial_perks, editable=False)
    strength = models.PositiveSmallIntegerField()
    combat = models.JSONField(default=dict)
    combat_base = models.JSONField(default=dict)
    fame = models.PositiveIntegerField(default=0, db_index=True)
    next_attack = models.DateTimeField(null=True)
    speed = models.PositiveSmallIntegerField()
    luck = models.PositiveSmallIntegerField()
    defense = models.PositiveSmallIntegerField(default=6)
    stamina = models.PositiveSmallIntegerField(default=6)
    wounds = models.PositiveSmallIntegerField(default=0)
    equipment = models.JSONField(default=dict)
    potions = models.JSONField(default=dict)
    gold_charm = models.BooleanField(default=False)
    released = models.BooleanField(default=False)
    resting = models.BooleanField(default=False)
    stage = models.PositiveSmallIntegerField(default=0)
    destination = models.CharField(max_length=16, blank=True)
    ready = models.DateTimeField(null=True)
    notified_ready = models.DateTimeField(null=True, editable=False)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(tier__range=(1, 6)), name='valid_dragon_tier'),
            models.UniqueConstraint(fields=['keeper', 'breeding_id'], name='one_egg_per_breeding'),
        ]

    def save(self, *args, **kwargs):
        genes = self.perk_ids
        if (not isinstance(genes, list) or len(genes) != 3
                or any(not isinstance(key, str) or key not in genetics.PERKS for key in genes)
                or len(set(genes)) != 3):
            raise ValueError('Smok musi mieć trzy różne perki z katalogu.')
        return super().save(*args, **kwargs)

    @property
    def max_hp(self):
        return round(genetics.scaled(50 + 4*self.stamina, self.tier)) + 29*self.stage

    @property
    def hp(self):
        return max(0, self.max_hp - self.wounds)

    @property
    def endurance(self):
        return genetics.scaled(self.stamina, self.tier) + self.stage

    @property
    def rest_seconds(self):
        return 5 + math.ceil(self.wounds / self.endurance)

    @classmethod
    def egg(cls, keeper, name, sex=None):
        from .arena import roll_combat_base

        return cls.objects.create(
            keeper=keeper, name=name, sex=sex or random_sex(),
            element=random.choice(['Ogień', 'Lód', 'Las']),
            combat_base=roll_combat_base(),
            strength=random.randint(1, 8) + random.randint(0, 7), speed=random.randint(1, 8) + random.randint(0, 7),
            luck=random.randint(1, 8) + random.randint(0, 7),
            defense=random.randint(1, 8) + random.randint(0, 7), stamina=random.randint(1, 8) + random.randint(0, 7),
        )

    @classmethod
    def offspring(cls, keeper, name, mother, father, breeding_id):
        from .arena import SKILLS

        combat_base = {
            key: max(0, random.choice([mother.combat_base.get(key, base),
                                       father.combat_base.get(key, base)])
                     + random.choice([-1, 0, 0, 1]))
            for key, (_, base, _, _) in SKILLS.items()
        }
        genes = {
            field: (random.choice([mother.element, father.element]) if field == 'element' else
                    max(1, min(15, random.choice([getattr(mother, field), getattr(father, field)])
                               + random.choice([-1, 0, 0, 1]))))
            for field in genetics.GENES
        }
        return cls.objects.create(
            keeper=keeper, name=name, mother=mother, father=father, breeding_id=breeding_id,
            tier=genetics.inherit_tier(mother.tier, father.tier),
            perk_ids=genetics.inherit_perks(mother.perk_ids, father.perk_ids),
            combat_base=combat_base, **genes,
        )


class ExpeditionReport(models.Model):
    owner = models.ForeignKey(Keeper, null=True, on_delete=models.CASCADE)
    dragon = models.ForeignKey(Dragon, on_delete=models.CASCADE)
    dragon_name = models.CharField(max_length=24)
    location = models.CharField(max_length=64)
    started = models.DateTimeField(null=True)
    returned = models.DateTimeField()
    collected = models.DateTimeField(null=True)
    damage = models.PositiveIntegerField(null=True)
    gold = models.PositiveIntegerField(default=0)
    item = models.CharField(max_length=48)
    fame = models.PositiveSmallIntegerField(default=0)
    multiplier = models.PositiveSmallIntegerField(default=1)
    bonus_percent = models.PositiveIntegerField(default=0)
    bonus_gold = models.PositiveIntegerField(default=0)
    loot = models.JSONField(default=dict)
    quantity = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['-returned', '-pk']
        constraints = [
            models.UniqueConstraint(fields=['dragon'], condition=models.Q(collected=None),
                                    name='one_pending_expedition')
        ]


class Duel(models.Model):
    winning_keeper = models.ForeignKey(Keeper, null=True, related_name='+', on_delete=models.CASCADE)
    losing_keeper = models.ForeignKey(Keeper, null=True, related_name='+', on_delete=models.CASCADE)
    attacker_won = models.BooleanField(null=True)
    fame_gained = models.PositiveSmallIntegerField(default=0)
    fame_lost = models.PositiveSmallIntegerField(default=0)
    winner = models.ForeignKey(Dragon, on_delete=models.CASCADE, related_name='wins')
    loser = models.ForeignKey(Dragon, on_delete=models.CASCADE, related_name='losses')
    finished = models.DateTimeField(auto_now_add=True)
    rounds = models.JSONField()

    class Meta:
        ordering = ['-pk']


class Notification(models.Model):
    report = models.ForeignKey(ExpeditionReport, on_delete=models.SET_NULL, null=True, blank=True)
    keeper = models.ForeignKey(Keeper, on_delete=models.CASCADE, related_name='notifications')
    dragon = models.ForeignKey(Dragon, on_delete=models.SET_NULL, null=True)
    event_key = models.CharField(max_length=80)
    kind = models.CharField(max_length=16)
    title = models.CharField(max_length=80)
    detail = models.CharField(max_length=255)
    occurred = models.DateTimeField()

    class Meta:
        ordering = ['-occurred', '-pk']
        constraints = [
            models.UniqueConstraint(fields=['keeper', 'event_key'], name='one_notification_per_event')
        ]
        indexes = [models.Index(fields=['keeper', '-occurred', '-id'])]


class Auction(models.Model):
    dragon = models.ForeignKey(Dragon, on_delete=models.PROTECT)
    seller = models.ForeignKey(Keeper, on_delete=models.PROTECT)
    leader = models.ForeignKey(Keeper, null=True, related_name='leading', on_delete=models.PROTECT)
    start_price = models.PositiveIntegerField()
    price = models.PositiveIntegerField()
    ends = models.DateTimeField(db_index=True)
    commission = models.PositiveSmallIntegerField()
    claimed = models.BooleanField(default=False)
    paid = models.BooleanField(default=False)
    announced = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['dragon'], condition=models.Q(claimed=False),
                                               name='one_listing_per_dragon')]


class Operation(models.Model):
    keeper = models.ForeignKey(Keeper, on_delete=models.PROTECT)
    token = models.UUIDField(unique=True)
    action = models.CharField(max_length=24)
    occurred = models.DateTimeField(auto_now_add=True)


class GoldEntry(models.Model):
    item_order = models.ForeignKey("ItemOrder", null=True, on_delete=models.PROTECT)
    keeper = models.ForeignKey(Keeper, on_delete=models.PROTECT)
    auction = models.ForeignKey(Auction, null=True, on_delete=models.PROTECT)
    reason = models.CharField(max_length=24)
    delta = models.BigIntegerField()
    balance = models.PositiveBigIntegerField()
    occurred = models.DateTimeField(auto_now_add=True)


class ItemOrder(models.Model):
    owner = models.ForeignKey(Keeper, on_delete=models.PROTECT)
    side = models.CharField(max_length=4, choices=[('buy', 'Kupno'), ('sell', 'Sprzedaż')])
    item = models.CharField(max_length=48)
    price = models.PositiveIntegerField()
    quantity = models.PositiveIntegerField()
    remaining = models.PositiveIntegerField()
    cancelled = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(price__gt=0), name='item_order_positive_price'),
            models.CheckConstraint(condition=models.Q(remaining__lte=models.F('quantity')), name='item_order_quantity'),
        ]


class ItemOrderEvent(models.Model):
    order = models.ForeignKey(ItemOrder, on_delete=models.PROTECT)
    actor = models.ForeignKey(Keeper, on_delete=models.PROTECT)
    kind = models.CharField(max_length=12)
    quantity = models.PositiveIntegerField()
    occurred = models.DateTimeField(auto_now_add=True)
