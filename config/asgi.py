import os
from channels.auth import AuthMiddlewareStack
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.security.websocket import AllowedHostsOriginValidator
from django.core.asgi import get_asgi_application
from django.urls import path

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
http = get_asgi_application()
from game.consumers import Events

application = ProtocolTypeRouter({
    'http': http,
    'websocket': AllowedHostsOriginValidator(AuthMiddlewareStack(
        URLRouter([path('ws/events/', Events.as_asgi())])
    )),
})
