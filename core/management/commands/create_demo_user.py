from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

USERNAME = "demo"
PASSWORD = "demo1234"


class Command(BaseCommand):
    help = "Create (or reset) the demo dashboard user: demo / demo1234."

    def handle(self, *args, **options):
        User = get_user_model()
        user, created = User.objects.get_or_create(
            username=USERNAME, defaults={"is_active": True}
        )
        user.is_active = True
        user.set_password(PASSWORD)
        user.save()
        verb = "Created" if created else "Reset"
        self.stdout.write(
            self.style.SUCCESS(
                f"{verb} demo user  |  username: {USERNAME}  |  password: {PASSWORD}"
            )
        )
