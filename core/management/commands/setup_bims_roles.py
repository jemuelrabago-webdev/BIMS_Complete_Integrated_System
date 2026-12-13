from django.core.management.base import BaseCommand
from django.contrib.auth.models import Group

class Command(BaseCommand):
    help = "Create the standard BIMS role groups. Assign individual users separately after reviewing least-privilege access."
    roles = ["System Administrator", "Punong Barangay", "Barangay Secretary", "Barangay Treasurer", "Barangay Tanod", "Lupon Personnel", "BHW"]
    def handle(self, *args, **options):
        for name in self.roles:
            _, created = Group.objects.get_or_create(name=name)
            self.stdout.write(("Created " if created else "Exists: ") + name)
        self.stdout.write(self.style.SUCCESS("Role groups are ready. Review Django permissions and assign users carefully."))
