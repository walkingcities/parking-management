from django.conf import settings
from django.core.management.base import BaseCommand

from parking.views import claimed


class Command(BaseCommand):
    help = "Print the initial setup code to an operator's private terminal."

    def handle(self, **options):
        if claimed():
            self.stdout.write("Setup is complete. Sign in with your staff email.")
        else:
            self.stdout.write("Private setup code (keep off screen shares): " + settings.SETUP_CODE)
