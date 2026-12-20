from django_resaas.db import models



class EmployeeSalary(models.BaseModel):
    employee = models.ForeignKey(
        'hr.Employee',
        on_delete=models.CASCADE,
        related_name='salaries'
    )

    base_salary = models.MoneyField(default_currency="MZN", max_digits=12, decimal_places=2)
    effective_date = models.DateField()
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['-effective_date']

    class RESAAS:
        label_field = "employee__person__full_name"
        search_fields = ["employee__person__full_name"]
        crud = True

    def __str__(self):
        return f"{self.employee} - {self.base_salary}"