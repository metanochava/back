from django_resaas.saas.core.base.views import BaseAPIView
from health.services.document_edit_policy import DocumentEditWindowMixin, check_editable
from django_resaas.saas.core.base.views import registerView

from health.models.itemreceita import ItemReceita
from health.serializers.itemreceita import ItemReceitaSerializer


@registerView('itemreceitas')
# edited only by its author, within 24 h (document_edit_policy)
class ItemReceitaAPIView(DocumentEditWindowMixin, BaseAPIView):
    queryset = ItemReceita.objects.all()
    serializer_class = ItemReceitaSerializer

    # an item is part of its prescription: adding, changing or removing one is
    # editing the prescription, so the prescription's own author and window apply
    # (the item's window alone would let a new item reach a closed prescription)
    def perform_create(self, serializer):
        check_editable(self.request, serializer.validated_data["receita"])
        super().perform_create(serializer)

    def perform_update(self, serializer):
        check_editable(self.request, serializer.instance.receita)
        if "receita" in serializer.validated_data:
            check_editable(self.request, serializer.validated_data["receita"])
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        check_editable(self.request, instance.receita)
        super().perform_destroy(instance)