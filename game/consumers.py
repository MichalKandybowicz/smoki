import asyncio

from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.utils import timezone

from .models import Dragon


class Events(AsyncJsonWebsocketConsumer):
    timer = None

    async def connect(self):
        user = self.scope['user']
        if not user.is_authenticated:
            await self.close()
            return
        self.group = f'keeper.{user.pk}'
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.channel_layer.group_add('exchange', self.channel_name)
        await self.accept()
        await self.changed({})

    async def duel(self, event):
        await self.send_json(event)

    async def changed(self, event):
        if self.timer:
            self.timer.cancel()
        await self.send_json({'type': 'refresh'})
        self.timer = asyncio.create_task(self.watch())

    async def watch(self):
        pending = Dragon.objects.filter(
            keeper__user=self.scope['user'], ready__gt=timezone.now(), released=False
        ).order_by('ready')
        async for d in pending:
            await asyncio.sleep(max(0, (d.ready - timezone.now()).total_seconds()))
            if await pending.filter(pk=d.pk, ready=d.ready).aexists():
                info = 'koniec odpoczynku' if d.resting else 'powrót z wyprawy' if d.destination else (
                    'czas na wyklucie' if not d.stage else 'koniec wzrostu')
                await self.send_json({'type': 'ready', 'message': f'{d.name} · {info}'})

    async def disconnect(self, code):
        if self.timer:
            self.timer.cancel()
        await self.channel_layer.group_discard('exchange', self.channel_name)
        if hasattr(self, 'group'):
            await self.channel_layer.group_discard(self.group, self.channel_name)
