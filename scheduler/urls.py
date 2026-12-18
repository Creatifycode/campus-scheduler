from django.contrib.auth.decorators import login_required
from django.urls import path

from . import views

urlpatterns = [
    path('', views.dashboard_view, name='dashboard'),
    path('register/', views.register_view, name='register'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('profile/', views.profile_view, name='profile'),
    path(
        'profile/password/',
        login_required(views.ProfilePasswordChangeView.as_view()),
        name='password_change',
    ),
    path('resources/', views.resources_view, name='resources'),
    path('bookings/new/', views.create_booking_view, name='create_booking'),
    path(
        'api/resources/<int:resource_id>/bookings/',
        views.resource_bookings_api,
        name='resource_bookings_api',
    ),
    path('bookings/<int:pk>/cancel/', views.cancel_booking_view, name='cancel_booking'),
    path('manage/bookings/', views.manage_bookings_view, name='manage_bookings'),
    path(
        'manage/bookings/<int:pk>/status/',
        views.update_booking_status_view,
        name='update_booking_status',
    ),
    path('manage/resources/', views.manage_resources_view, name='manage_resources'),
]
