from django.core.management.base import BaseCommand
from medicines.notification_service import send_expiry_reminders


class Command(BaseCommand):
    help = "Send email reminders for medicines expiring in 30, 15, 7 or 1 day(s)."

    def handle(self, *args, **options):
        result = send_expiry_reminders()
        self.stdout.write(
            f"Expiry reminders: {result['sent']} sent, "
            f"{result['skipped']} already sent, {result['failed']} failed."
        )
