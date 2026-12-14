from django.contrib import admin

from .models import Building, Equipment, Lesson, Room

from django import forms

from bookings.models import Booking
from .selectors import overlapping

@admin.register(Building)
class BuildingAdmin(admin.ModelAdmin):
    list_display = ("name", "address")       
    search_fields = ("name",)                


@admin.register(Equipment)
class EquipmentAdmin(admin.ModelAdmin):
    search_fields = ("name",)


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("number", "building", "capacity", "is_active")
    list_filter = ("building", "is_active", "equipment")  
    search_fields = ("number",)
    filter_horizontal = ("equipment",)      

class LessonAdminForm(forms.ModelForm):
    class Meta:
        model = Lesson
        fields = "__all__"

    def clean(self):
        data = super().clean()

        room = data.get("room")
        start = data.get("start")
        end = data.get("end")

        if room is None or start is None or end is None:
            return data

        Room.objects.select_for_update().get(pk=room.pk)

        bookings = Booking.objects.filter(
            room=room,
            status=Booking.Status.ACTIVE,
        )
        if overlapping(bookings, start, end).exists():
            self.add_error("start", "В это время аудитория уже забронирована.")

        return data

@admin.register(Lesson)
class LessonAdmin(admin.ModelAdmin):
    form = LessonAdminForm
    list_display = ("subject", "lesson_type", "room", "start", "end", "source")
    list_filter = ("source", "lesson_type", "room__building")
    search_fields = ("subject", "teacher", "groups", "room__number")
    date_hierarchy = "start"              
    autocomplete_fields = ("room",)         