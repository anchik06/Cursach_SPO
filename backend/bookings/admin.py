from django import forms
from django.contrib import admin
from django.utils import timezone
from rest_framework.exceptions import ValidationError as APIValidationError

from rooms.models import Lesson, Room
from rooms.rules import validate_interval
from rooms.selectors import overlapping

from .models import Booking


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

        if self.instance.pk is None or {"room", "start", "end", "status"}.intersection(self.changed_data):
            try:
                validate_interval(start, end)
            except APIValidationError as error:
                for field, messages in error.detail.items():
                    self.add_error(None if field == "non_field_errors" else field, messages)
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

    def save_model(self, request, obj, form, change):
        if obj.status == Booking.Status.ACTIVE:
            obj.cancelled_at = None
        elif not change or "status" in form.changed_data:
            obj.cancelled_at = timezone.now()

        super().save_model(request, obj, form, change)
