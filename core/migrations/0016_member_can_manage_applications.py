from django.db import migrations, models


def preserve_application_access(apps, schema_editor):
    Member = apps.get_model("core", "Member")
    database = schema_editor.connection.alias
    Member.objects.using(database).filter(can_manage_members=True).update(
        can_manage_applications=True
    )


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0015_member_public_team_visible"),
    ]

    operations = [
        migrations.AddField(
            model_name="member",
            name="can_manage_applications",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(preserve_application_access, migrations.RunPython.noop),
    ]
