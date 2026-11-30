from django.contrib.auth.management import create_permissions
from django.db import migrations


def create_role_groups(apps, schema_editor):
    using = schema_editor.connection.alias
    domain_apps = ("menu", "inventory", "tables", "orders")

    for app_label in domain_apps:
        app_config = apps.get_app_config(app_label)
        app_config.models_module = True
        create_permissions(app_config, verbosity=0, interactive=False, using=using, apps=apps)
        app_config.models_module = None

    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")

    manager_group, _ = Group.objects.using(using).get_or_create(name="Manager")
    manager_perms = Permission.objects.using(using).filter(
        content_type__app_label__in=domain_apps
    )
    manager_group.permissions.set(manager_perms)

    staff_group, _ = Group.objects.using(using).get_or_create(name="Staff")
    staff_codenames = {
        "view_category",
        "view_menuitem",
        "view_recipeingredient",
        "view_inventoryitem",
        "view_stockmovement",
        "view_stockalert",
        "view_table",
        "view_reservation",
        "add_reservation",
        "change_reservation",
        "view_order",
        "add_order",
        "change_order",
        "view_orderitem",
        "add_orderitem",
        "change_orderitem",
    }
    staff_perms = Permission.objects.using(using).filter(
        content_type__app_label__in=domain_apps,
        codename__in=staff_codenames,
    )
    staff_group.permissions.set(staff_perms)


def remove_role_groups(apps, schema_editor):
    using = schema_editor.connection.alias
    Group = apps.get_model("auth", "Group")
    Group.objects.using(using).filter(name__in=["Manager", "Staff"]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
        ("inventory", "0002_initial"),
        ("menu", "0001_initial"),
        ("tables", "0001_initial"),
        ("orders", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(create_role_groups, remove_role_groups),
    ]
