from django.db import migrations, models


def ensure_show_phone_column(apps, schema_editor):
    """Adopt the existing Neon preference column, or add it on fresh databases."""
    Member = apps.get_model("core", "Member")
    table_name = Member._meta.db_table
    with schema_editor.connection.cursor() as cursor:
        existing_columns = {
            column.name
            for column in schema_editor.connection.introspection.get_table_description(
                cursor, table_name
            )
        }

    if "show_phone_to_members" in existing_columns:
        return

    phone_visibility_field = models.BooleanField(default=False)
    Member.add_to_class("show_phone_to_members", phone_visibility_field)
    schema_editor.add_field(Member, phone_visibility_field)


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0019_member_show_email_to_members"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunPython(
                    ensure_show_phone_column,
                    migrations.RunPython.noop,
                ),
            ],
            state_operations=[
                migrations.AddField(
                    model_name="member",
                    name="show_phone_to_members",
                    field=models.BooleanField(default=False),
                ),
            ],
        ),
    ]
