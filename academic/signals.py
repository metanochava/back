def create_academica_groups(sender, **kwargs):
    if kwargs.get("app_config").name != "academic":
        return

    from django_resaas.organizations.models.entity_type import EntityType

    if not EntityType.objects.exists():
        return

    from django_resaas.saas.core.utils.group_creator import group_creator
    from academic.profiles import ENSINO_PROFILES

    group_creator(ENSINO_PROFILES)
