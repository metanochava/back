from django_resaas.db import models


class EmployeeGoalStatus(models.TextChoices):
    NOT_STARTED = "not_started", "Not Started"
    IN_PROGRESS = "in_progress", "In Progress"
    COMPLETED = "completed", "Completed"
    MISSED = "missed", "Missed"
