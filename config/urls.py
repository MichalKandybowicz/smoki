from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path
from game import views

urlpatterns = [
    path('', views.home),
    path('login/', LoginView.as_view(template_name='auth.html')),
    path('logout/', LogoutView.as_view()),
    path('register/', views.register),
    path('arena/<int:dragon_id>/', views.rivals),
    path('players/<int:user_id>/', views.profile, name='profile'),
    path('ranking/', views.ranking),
    path('reports/', views.reports),
    path('state/', views.state),
]
