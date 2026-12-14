from django.contrib import admin
from django.utils import timezone

from .models import Booking

from django import forms

from rooms.models import Lesson, Room
from rooms.selectors import overlapping

class BookingAdminForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = "__all__"

    def clean(self):
        data = super().clean()

        room = data.get("room")
        start = data.get("start")
        end = data.get("end")

        if room is None or start is None or end is None:
            return data

        if data.get("status") != Booking.Status.ACTIVE:
            return data

        Room.objects.select_for_update().get(pk=room.pk)

        lessons = Lesson.objects.filter(room=room)
        if overlapping(lessons, start, end).exists():
            self.add_error("start", "В это время в аудитории идёт занятие.")

        return data

@admin.action(description="Отменить выбранные брони")
def cancel_selected(modeladmin, request, queryset):
    count = queryset.filter(status=Booking.Status.ACTIVE).update(
        status=Booking.Status.CANCELLED, cancelled_at=timezone.now()
    )
    modeladmin.message_user(request, f"Отменено броней: {count}")


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    form = BookingAdminForm
    list_display = ("room", "user", "start", "end", "status", "created_at")
    list_filter = ("status", "room__building")
    search_fields = ("room__number", "user__username", "purpose")
    date_hierarchy = "start"
    autocomplete_fields = ("room", "user")
    readonly_fields = ("created_at", "cancelled_at")
    actions = [cancel_selected]