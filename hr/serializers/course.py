# hr/serializers/course.py

from django_resaas.serializers import BaseSerializer

from hr.models.course import Course


class CourseSerializer(BaseSerializer):

    class Meta:
        model = Course
        fields = "__all__"
