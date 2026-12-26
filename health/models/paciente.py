from django_resaas.db import models

class Paciente(models.BaseModel):
    STATUS_CHOICES=[
        ("Active","Active"),
        ("Inactive","Inactive"),
        ("Deceased","Deceased")
    ]

    nid=models.CharField(max_length=50)
    person=models.ForeignKey(
        "useraccess.Person",
        on_delete=models.CASCADE,
        related_name="pacientes"
    )
    status=models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="Active"
    )
    religion=models.CharField(
        max_length=150,
        null=True,
        blank=True
    )
    clinical_alert=models.TextField(
        null=True,
        blank=True
    )
    special_needs=models.TextField(
        null=True,
        blank=True
    )
    care_preferences=models.TextField(
        null=True,
        blank=True
    )

    # Patient portal (self-service area) of THIS Entity - granted/revoked by
    # staff (grant_portal_access / revoke_portal_access), never by the
    # client; see saude/services/patient_portal_service.py.
    portal_access = models.BooleanField(default=False, editable=False)
    portal_access_granted_at = models.DateTimeField(null=True, blank=True, editable=False)
    portal_access_granted_by = models.ForeignKey(
        "useraccess.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        editable=False,
    )

    class Meta:
        verbose_name="Paciente"
        verbose_name_plural="Pacientes"
        constraints=[
            models.UniqueConstraint(
                fields=["person","branch"],
                name="unique_patient_person_branch"
            ),
            models.UniqueConstraint(
                fields=["nid","branch"],
                name="unique_patient_nid_branch"
            )
        ]

    class RESAAS:
        # its Person is listed among the people of the Entity
        person_membership = "person"
        label_field="person.full_name"
        search_fields=[
            "nid",
            "person__name",
            "person__surname",
            "person__full_name",
            "person__email",
            "person__phone"
        ]
        crud=True
        routes={
            "list":"list_paciente",
            "view":"view_paciente",
            "add":"add_paciente",
            "change":"change_paciente"
        }

    @property
    def emergency_contact(self):
        """The person's emergency PersonContact (replaces the legacy
        person_a_contactar/numero_a_contactar columns) - the emergency-
        flagged one if any, otherwise their first contact, or None."""
        contacts = self.person.contacts
        return contacts.filter(is_emergency=True).first() or contacts.first()

    def __str__(self):
        return f"{self.person.full_name} ({self.nid})"