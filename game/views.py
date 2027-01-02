from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import F, Sum, Window
from django.db.models.functions import Rank
from django.http import JsonResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .activities import complete_ready
from .forms import ProfileForm
from .genetics import breeding_config
from .notifications import inbox, mark_seen, record_ready
from .models import Dragon, Keeper, ExpeditionReport
from .arena import MOVES, PERCENT_STATS, SKILLS, TRAINING, TRAINING_GAINS, opponents, fame_stake, history as duel_history
from uuid import UUID
from django.conf import settings
from .item_exchange import ACTIONS, trade_items, item_board, item_market_data
from .exchange import trade, board, slot_price
from .models import Operation, GoldEntry
from .rules import HATCHERY_PRICES, MARKET, RECIPES, PRICE, describe, play, region_knowledge, KNOWLEDGE_STEP


def register(request):
    form = UserCreationForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        login(request, form.save())
        return redirect('/')
    return render(request, 'auth.html', {'form': form, 'register': True})


@login_required
def home(request):
    with transaction.atomic():
        keeper, created = Keeper.objects.get_or_create(user=request.user)
        if created:
            Dragon.egg(keeper, 'Astra')
    return render(request, 'game.html')


@login_required
@require_http_methods(['GET', 'POST'])
def state(request):
    message = ''
    selected = None
    with transaction.atomic():
        keeper = Keeper.objects.select_for_update().get(user=request.user)
        now = timezone.now()
        if request.method == 'POST':
            try:
                action = request.POST.get('action', '')
                trades = {'list', 'bid', 'payout', 'claim'} | ACTIONS
                token = request.POST.get('token')
                fresh = True
                if token or action in trades | {'buy', 'expand', 'expand_hatchery', 'train', 'craft', 'equip', 'use_item'}:
                    try:
                        key = UUID(token or '')
                    except ValueError:
                        raise ValueError('Odśwież formularz operacji.')
                    op, fresh = Operation.objects.get_or_create(token=key, defaults={'keeper': keeper, 'action': action})
                    if op.keeper_id != keeper.pk or op.action != action:
                        raise ValueError('Nieprawidłowy identyfikator operacji.')
                if not fresh:
                    message = 'Operacja została już wykonana.'
                elif action in ACTIONS:
                    message = trade_items(keeper, request.POST, now)
                elif action in trades:
                    message = trade(keeper, request.POST, now)
                elif action == 'seen':
                    mark_seen(keeper, request.POST)
                else:
                    before = keeper.gold
                    dragon, message = play(keeper, request.POST, now)
                    if keeper.gold != before:
                        GoldEntry.objects.create(keeper=keeper, reason=action, delta=keeper.gold-before, balance=keeper.gold)
                    selected = dragon.pk if dragon and not dragon.released else None
            except (ValueError, Dragon.DoesNotExist) as exc:
                transaction.set_rollback(True)
                return JsonResponse({'error': str(exc) if isinstance(exc, ValueError)
                                     else 'Brak smoka.'}, status=400)
        complete_ready(keeper, now)
        battles = duel_history(keeper)
        knowledge = region_knowledge(keeper)
        owned = list(keeper.dragon_set.filter(released=False).select_related('mother', 'father').order_by('pk'))
        record_ready(keeper, owned, now)
        auctions = board(keeper, now)
        notifications = inbox(keeper)
        dragons = [describe(d, now, knowledge) for d in owned]
    if request.method == 'POST':
        async_to_sync(get_channel_layer().group_send)(
            'exchange' if action in trades and fresh else f'keeper.{request.user.pk}', {'type': 'changed'})
    return JsonResponse(dict(now=now.timestamp(), notifications=notifications, gold=keeper.gold, price=PRICE,
                             hatchery_slots=keeper.hatchery_slots, hatchery_price=HATCHERY_PRICES[keeper.hatchery_slots-2] if keeper.hatchery_slots < 6 else None,
                             genetics=breeding_config(), breeding_id=keeper.breeding_sequence,
                             knowledge=knowledge, knowledge_step=KNOWLEDGE_STEP,
                             capacity=keeper.capacity, slot_price=slot_price(keeper), auctions=auctions, auction_fee=settings.AUCTION_FEE, auction_hours=settings.AUCTION_HOURS, commission=settings.AUCTION_COMMISSION_PERCENT,
                             item_orders=item_board(keeper), item_market=item_market_data(now),
                             extension_minutes=settings.AUCTION_EXTENSION_MINUTES, extension_window=settings.AUCTION_EXTENSION_WINDOW_MINUTES, market=MARKET, training=TRAINING, skills=SKILLS,
                             moves=MOVES, percent_stats=PERCENT_STATS, gains=TRAINING_GAINS, battles=battles,
                             recipes=RECIPES, inventory=keeper.inventory, dragons=dragons,
                             selected=selected, message=message))


@login_required
@require_http_methods(['GET'])
def reports(request):
    history = ExpeditionReport.objects.filter(
        owner__user=request.user, collected__isnull=False)
    dragons = history.order_by('dragon_name', 'dragon_id').values_list(
        'dragon_id', 'dragon_name').distinct()
    locations = history.order_by('location').values_list('location', flat=True).distinct()
    report_id = request.GET.get('report', '')
    if report_id:
        if not report_id.isdecimal() or len(report_id) > 18:
            return JsonResponse({'error': 'Nieprawidłowy raport.'}, status=400)
        history = history.filter(pk=int(report_id))
    selected = request.GET.get('dragon', '')
    location = request.GET.get('location', '')
    if selected:
        if not selected.isdecimal() or len(selected) > 18:
            return JsonResponse({'error': 'Nieprawidłowy smok.'}, status=400)
        history = history.filter(dragon_id=int(selected))
    if location:
        history = history.filter(location=location)
    page = Paginator(history, 10).get_page(request.GET.get('page'))
    return render(request, 'reports.html', {
        'page': page, 'dragons': dragons, 'locations': locations,
        'selected': selected, 'location': location,
        'totals': history.aggregate(gold=Sum('gold', default=0), items=Sum('quantity', default=0), fame=Sum('fame', default=0)),
    })


@login_required
@require_http_methods(['GET'])
def ranking(request):
    dragons = (Dragon.objects.filter(stage__gt=0, released=False)
               .select_related('keeper__user')
               .annotate(place=Window(Rank(), order_by=F('fame').desc()))
               .order_by('-fame', 'pk'))
    return render(request, 'ranking.html', {
        'page': Paginator(dragons, 20).get_page(request.GET.get('page')),
    })


@login_required
@require_http_methods(['GET'])
def rivals(request, dragon_id):
    d = get_object_or_404(Dragon, pk=dragon_id, keeper__user=request.user,
                          released=False, listed=False, team=True, stage__gt=0)
    return JsonResponse({'rivals': [
        dict(id=r.pk, name=r.name, element=r.element, fame=r.fame,
             gain=fame_stake(d.fame, r.fame), loss=min(d.fame, fame_stake(r.fame, d.fame)))
        for r in opponents(d)
    ]})


@login_required
@require_http_methods(['GET', 'POST'])
def profile(request, user_id):
    keeper = get_object_or_404(Keeper.objects.select_related('user'), user_id=user_id,
                               user__is_active=True)
    if request.method == 'GET' and request.GET.get('fragment') != '1':
        return redirect(f'/#profil/{user_id}')
    own = keeper.user_id == request.user.pk
    if request.method == 'POST' and not own:
        return HttpResponseForbidden('Możesz edytować tylko własny profil.')
    form = ProfileForm(request.POST if request.method == 'POST' else None, instance=keeper) if own else None
    if request.method == 'POST' and form.is_valid():
        Keeper.objects.filter(pk=keeper.pk).update(description=form.cleaned_data['description'])
        return redirect(f'/players/{user_id}/?fragment=1' if request.GET.get('fragment') == '1' else f'/#profil/{user_id}')
    from .arena import combat_stats
    from .rules import attributes, STAGES
    from .genetics import visible, perk_info
    team = list(keeper.dragon_set.filter(team=True, released=False, listed=False, stage__gt=0).order_by('pk'))
    labels = {'strength': 'Siła', 'speed': 'Szybkość', 'luck': 'Szczęście',
              'defense': 'Obrona', 'stamina': 'Wytrzymałość'}
    for dragon in team:
        dragon.profile_age = STAGES[dragon.stage]
        dragon.profile_hue = {'Las': -30, 'Lód': 40, 'Ogień': 210}.get(dragon.element, 0)
        dragon.profile_stats = [(labels[key], value) for key, value in attributes(dragon).items()]
        dragon.profile_combat = [(SKILLS[key][0], value) for key, value in combat_stats(dragon).items()]
        dragon.profile_perks = [perk_info(key) for key in visible(dragon)]
    return render(request, 'player_profile.html', {
        'profile_keeper': keeper, 'form': form,
        'team': team,
    }, status=400 if request.method == 'POST' else 200)
