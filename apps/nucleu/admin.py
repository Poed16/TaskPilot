from django.contrib import admin

from .models import UnitateMilitara, UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "email_to", "default_reminder_minutes", "updated_at")


@admin.register(UnitateMilitara)
class UnitateMilitaraAdmin(admin.ModelAdmin):
    list_display = ("denumire", "indicativ", "parinte", "comandant_nume", "activa", "updated_at")
    list_filter = ("activa", "parinte")
    search_fields = ("denumire", "indicativ", "parinte__denumire", "comandant_nume")
    fieldsets = (
        (None, {"fields": ("denumire", "indicativ", "parinte", "activa")}),
        (
            "Aprobă documentele (colțul „APROB” din documentele contabile)",
            {"fields": ("comandant_functie", "comandant_grad", "comandant_nume")},
        ),
    )
