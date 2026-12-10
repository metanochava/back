from django_resaas.saas.core.base.serializers import BaseSerializer
from health.models.receitamedica import ReceitaMedica
from rest_framework import serializers

from django_resaas.saas.serializers.user import UserSerializer
from django_resaas.useraccess.models.user import User

class ReceitaMedicaSerializer(BaseSerializer):
    
    class Meta:
        model = ReceitaMedica
        fields = "__all__"
    

    # the prescription's patient is its consultation's (read only: the edit page's
    # header shows it from the prescription itself)
    paciente = serializers.SerializerMethodField()
    def get_paciente(self, obj):
        return str(obj.consulta.paciente_id) if obj.consulta_id else None

    # =========================
    # 👤 EMPLOYEE + PROFILE
    # =========================
    medico = serializers.SerializerMethodField()
    def get_medico(self, obj):

        if not obj.consulta.employee:
            return None

        # 🔥 user/profile
        user = getattr(obj.consulta.employee.person, 'user', None)

        if user:
            
            user = User.objects.get(id=user.id)
            user_data = UserSerializer( user,
                context={  **self.context, "include_fields": ["profile"] }
            ).data


            return {'name' : obj.consulta.employee.person.full_name, 'profile': user_data['profile'],
                    # the right menu's doctor dialog loads the doctor by it
                    'employee': str(obj.consulta.employee_id)}

        else:
            return None

   