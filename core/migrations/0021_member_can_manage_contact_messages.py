from django.db import migrations, models


def ensure_contact_messages_column(apps, schema_editor):
    """Adopt Neon’s legacy permission column, or add it on fresh databases."""
    Member = apps.get_model("core", "Member")
    table_name = Member._meta.db_table
    with schema_editor.connection.cursor() as cursor:
        existing_columns = {
            column.name
            for column in schema_editor.connection.introspection.get_table_description(
                cursor, table_name
            )
        }

    if "can_manage_contact_messages" in existing_columns:
        return

    permission_field = models.BooleanField(default=False)
    Member.add_to_class("can_manage_contact_messages", permission_field)
    schema_editor.add_field(Member, permission_field)


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0020_member_show_phone_to_members"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunPython(
                    ensure_contact_messages_column,
                    migrations.RunPython.noop,
                ),
            ],
            state_operations=[
                migrations.AddField(
                    model_name="member",
                    name="can_manage_contact_messages",
                    field=models.BooleanField(default=False),
                ),
            ],
        ),
    ]
