from django_resaas.db import models
from django.core.exceptions import ValidationError
from hr.models.employment_status import EmploymentStatus
from hr.models.employment_type import EmploymentType


# An employee's manager chain is only ever a handful of levels deep in
# practice; this bounds the cycle walk in clean() so corrupted data
# (e.g. imported directly, bypassing clean()) can never spin forever.
MAX_MANAGER_CHAIN_DEPTH = 50


class Employee(models.BaseModel):

    # ==========================================
    # RELATIONSHIPS
    # ==========================================

    person = models.ForeignKey(
        'useraccess.Person',
        on_delete=models.CASCADE,
        related_name='employees'
    )

    manager = models.ForeignKey(
        'hr.Employee',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='subordinates'
    )

    position = models.ForeignKey(
        'hr.JobPosition',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='employees'
    )

    job_grade = models.ForeignKey(
        'hr.JobGrade',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='employees'
    )

    # ==========================================
    # CORE FIELDS
    # ==========================================

    # Unique per Entity (see Meta.unique_together below), not globally -
    # two different Entities may legitimately reuse the same scheme
    # (e.g. both starting at EMP-2026-000001). blank=True so
    # EmployeeAPIView.perform_create can auto-generate it via
    # EmployeeNumberService when the caller doesn't supply one; existing
    # rows already carry a value from before this field allowed blanks.
    code = models.CharField(
        max_length=50,
        blank=True,
        db_index=True
    )

    employment_status = models.CharField(
        max_length=20,
        choices=EmploymentStatus.choices,
        default=EmploymentStatus.ACTIVE,
        null=True,
        blank=True,
    )

    employment_type = models.CharField(
        max_length=20,
        choices=EmploymentType.choices,
        null=True,
        blank=True,
    )

    work_email = models.EmailField(null=True, blank=True)
    work_phone = models.PhoneNumberField(max_length=30, null=True, blank=True)

    # ==========================================
    # PUBLIC PROFILE
    # ==========================================
    # What may be shown to anyone (the clinic's public site, the doctor
    # dialog of colleagues without HR permissions): never the HR data above.
    public_bio = models.TextField(null=True, blank=True)
    # "Portuguese, English" - free text, shown as written
    public_languages = models.CharField(max_length=200, null=True, blank=True)
    # the employee's ratings in this Entity count in the SaaS-wide average
    # of the same Person (EmployeeRating, hr/services/employee_rating_service.py)
    share_ratings_globally = models.BooleanField(default=True)

    # ==========================================
    # DATES
    # ==========================================

    hire_date = models.DateField()

    termination_date = models.DateField(
        null=True,
        blank=True
    )

    # ==========================================
    # VALIDATIONS
    # ==========================================

    def clean(self):

        super().clean()

        if self.manager and self.manager == self:

            raise ValidationError({
                "manager": "An employee cannot be their own manager."
            })

        if self.manager_id:

            current = self.manager
            depth = 0

            while current is not None:

                depth += 1

                if depth > MAX_MANAGER_CHAIN_DEPTH:
                    raise ValidationError({
                        "manager": "Manager chain is too deep - "
                        "possible corrupted data."
                    })

                if self.pk is not None and current.pk == self.pk:
                    raise ValidationError({
                        "manager": "This assignment would create a "
                        "management cycle (this employee already "
                        "manages, directly or indirectly, the chosen "
                        "manager)."
                    })

                current = current.manager

        if (
            self.hire_date and
            self.termination_date and
            self.termination_date < self.hire_date
        ):

            raise ValidationError({
                "termination_date":
                "The termination date cannot be earlier than the hire date."
            })

    # ==========================================
    # HELPERS
    # ==========================================

    @property
    def is_active(self):

        return self.termination_date is None

    # ==========================================
    # META
    # ==========================================

    class Meta:

        unique_together = (
            ('person', 'branch'),
            ('entity', 'code'),
        )

        indexes = [

            models.Index(fields=['code']),

            models.Index(fields=['hire_date']),

            models.Index(fields=['position']),

            models.Index(fields=['manager']),

            models.Index(fields=['person']),

        ]

    # ==========================================
    # RESAAS
    # ==========================================

    class RESAAS:
        # its Person is listed among the people of the Entity
        person_membership = "person"

        label_field = "code"

        # relation pickers show an Employee as a card (see
        # core/utils/relation_preview.py)
        preview = {
            "title": "person__full_name",
            "subtitle": ["code", "work_email"],
            "avatar": "person__photo",
            "meta": ["position__title"],
        }

        search_fields = [

            "code",

            "person__name",

            "person__surname",

            "person__full_name"

        ]

        crud = True

        routes = {

            'list': "list_employee",

            'view': "view_employee",

            'add': "add_employee",

            'change': "change_employee"

        }

    # ==========================================
    # STRING REPRESENTATION
    # ==========================================

    def __str__(self):

        position = (
            self.position
            if self.position
            else "Sem Cargo"
        )

        return f"{self.person.full_name} ({position})"
