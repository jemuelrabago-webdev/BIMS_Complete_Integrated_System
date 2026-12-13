import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def backfill_child_profiles(apps, schema_editor):
    Resident = apps.get_model("core", "Resident")
    ChildHealthRecord = apps.get_model("core", "ChildHealthRecord")
    ChildImmunizationRecord = apps.get_model("core", "ChildImmunizationRecord")

    for record in ChildImmunizationRecord.objects.select_related("resident").all().iterator():
        resident = record.resident
        child_profile, _ = ChildHealthRecord.objects.get_or_create(
            resident_id=resident.pk,
            defaults={
                "first_name": resident.first_name,
                "middle_name": resident.middle_name,
                "last_name": resident.last_name,
                "birth_date": resident.birth_date,
                "sex": resident.sex,
                "parent_guardian_name": "Parent / guardian not recorded",
                "parent_guardian_contact": resident.contact_number,
                "place_of_birth": "",
                "household_no": resident.household_no,
                "sitio_purok": resident.sitio_purok,
            },
        )
        record.child_profile_id = child_profile.pk
        record.save(update_fields=["child_profile"])


def restore_resident_links(apps, schema_editor):
    Resident = apps.get_model("core", "Resident")
    ChildHealthRecord = apps.get_model("core", "ChildHealthRecord")
    ChildImmunizationRecord = apps.get_model("core", "ChildImmunizationRecord")

    for child in ChildHealthRecord.objects.select_related("resident").all().iterator():
        resident = child.resident
        if resident is None:
            resident = Resident.objects.create(
                first_name=child.first_name or "Newborn",
                middle_name=child.middle_name,
                last_name=child.last_name or "Pending",
                birth_date=child.birth_date,
                sex=child.sex,
                household_no=child.household_no,
                sitio_purok=child.sitio_purok,
                contact_number=child.parent_guardian_contact,
                status="PENDING",
                notes=f"BHW parent/guardian: {child.parent_guardian_name}",
            )
            child.resident_id = resident.pk
            child.save(update_fields=["resident"])

        ChildImmunizationRecord.objects.filter(
            child_profile_id=child.pk,
            resident__isnull=True,
        ).update(resident_id=resident.pk)


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0027_childimmunizationrecord"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ChildHealthRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("first_name", models.CharField(blank=True, max_length=100)),
                ("middle_name", models.CharField(blank=True, max_length=100)),
                ("last_name", models.CharField(blank=True, max_length=100)),
                ("birth_date", models.DateField()),
                ("sex", models.CharField(blank=True, choices=[("Male", "Male"), ("Female", "Female")], max_length=10)),
                ("parent_guardian_name", models.CharField(max_length=200)),
                ("parent_guardian_contact", models.CharField(blank=True, max_length=30)),
                ("place_of_birth", models.CharField(blank=True, max_length=200)),
                ("household_no", models.CharField(blank=True, max_length=40)),
                ("sitio_purok", models.CharField(blank=True, max_length=120)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="bhw_child_records_created", to=settings.AUTH_USER_MODEL)),
                ("resident", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="child_health_record", to="core.resident")),
            ],
            options={
                "ordering": ["birth_date", "last_name", "first_name", "pk"],
            },
        ),
        migrations.AlterField(
            model_name="childimmunizationrecord",
            name="resident",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="legacy_immunization_records", to="core.resident"),
        ),
        migrations.AddField(
            model_name="childimmunizationrecord",
            name="child_profile",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name="immunization_records", to="core.childhealthrecord"),
        ),
        migrations.RunPython(backfill_child_profiles, restore_resident_links),
        migrations.AlterField(
            model_name="childimmunizationrecord",
            name="child_profile",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="immunization_records", to="core.childhealthrecord"),
        ),
        migrations.AlterModelOptions(
            name="childimmunizationrecord",
            options={
                "ordering": [
                    "-administered_date",
                    "child_profile__last_name",
                    "child_profile__first_name",
                ],
            },
        ),
    ]
