# hr/serializers/candidate.py

from django_resaas.serializers import BaseSerializer

from hr.models.candidate import Candidate


class CandidateSerializer(BaseSerializer):

    class Meta:
        model = Candidate
        fields = "__all__"
