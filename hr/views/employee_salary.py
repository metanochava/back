# hr/views/employee_salary.py

from django_resaas.views import BaseAPIView, registerView

from hr.models.employee_salary import EmployeeSalary
from hr.serializers.employee_salary import EmployeeSalarySerializer


@registerView('employeesalaries', module='hr')
class EmployeeSalaryAPIView(BaseAPIView):
    queryset = EmployeeSalary.objects.all()
    serializer_class = EmployeeSalarySerializer