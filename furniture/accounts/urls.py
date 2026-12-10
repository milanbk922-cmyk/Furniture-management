from django.urls import path
from . import views

urlpatterns= [
    path('login/', views.owner_login, name='login' ),
]