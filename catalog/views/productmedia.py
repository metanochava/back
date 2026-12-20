from django_resaas.views import BaseAPIView, registerView
from catalog.models.productmedia import ProductMedia
from catalog.serializers.productmedia import ProductMediaSerializer


@registerView("productmedias")
class ProductMediaAPIView(BaseAPIView):
    queryset = ProductMedia.objects.all()
    serializer_class = ProductMediaSerializer
