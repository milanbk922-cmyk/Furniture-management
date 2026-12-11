from django.urls import path
from . import views

urlpatterns= [
    path('login/', views.owner_login, name='login' ),
    path('logout/', views.owner_logout, name='logout'),
]