from django.contrib import admin

from .models import Booking, Resource, UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'club_name')
    list_filter = ('role',)
    search_fields = ('user__username', 'user__email', 'club_name')


@admin.register(Resource)
class ResourceAdmin(admin.ModelAdmin):
    list_display = ('name', 'resource_type', 'capacity', 'is_active')
    list_filter = ('resource_type', 'is_active')
    search_fields = ('name', 'description')


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ('title', 'resource', 'user', 'start_time', 'end_time', 'status', 'created_at')
    list_filter = ('status', 'resource__resource_type', 'resource')
    search_fields = ('title', 'resource__name', 'user__username', 'notes')
    list_select_related = ('resource', 'user')
    date_hierarchy = 'start_time'
