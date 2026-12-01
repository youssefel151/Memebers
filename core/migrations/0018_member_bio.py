from django.db import migrations, models


def ensure_bio_column(apps, schema_editor):
    """Add bio where missing, while adopting the pre-existing Neon column."""
    Member = apps.get_model("core", "Member")
    table_name = Member._meta.db_table
    with schema_editor.connection.cursor() as cursor:
        existing_columns = {
            column.name
            for column in schema_editor.connection.introspection.get_table_description(
                cursor, table_name
            )
        }

    if "bio" in existing_columns:
        return

    bio_field = models.TextField(blank=True, default="")
    Member.add_to_class("bio", bio_field)
    schema_editor.add_field(Member, bio_field)


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0017_joinapplication_assigned_to_joinapplication_member_and_more"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunPython(ensure_bio_column, migrations.RunPython.noop),
            ],
            state_operations=[
                migrations.AddField(
                    model_name="member",
                    name="bio",
                    field=models.TextField(blank=True, default=""),
                ),
            ],
        ),
    ]
