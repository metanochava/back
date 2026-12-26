from rest_framework import serializers

from django_resaas.saas.core.utils.translate import Translate
from django_resaas.serializers import BaseSerializer

from health.models.reception_queue import ReceptionQueue


class ReceptionQueueSerializer(BaseSerializer):
    class Meta:
        model = ReceptionQueue
        fields = "__all__"

    def _branch_id(self):
        return getattr(self.context.get("request"), "branch_id", None)

    def _refuse(self, message):
        raise serializers.ValidationError(Translate.tdc(self.context.get("request"), message))

    def validate_queue(self, value):
        if str(value.branch_id) != str(self._branch_id()):
            self._refuse("Choose a queue of this branch.")
        return value

    # the branch comes from the context, so DRF cannot check the constraint
    def validate_stage(self, value):
        same = ReceptionQueue.objects.filter(branch_id=self._branch_id(), stage=value)
        if self.instance:
            same = same.exclude(pk=self.instance.pk)
        if same.exists():
            self._refuse("This tab already has a queue.")
        return value
