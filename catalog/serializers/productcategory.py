from django_resaas.serializers import BaseSerializer
from catalog.models.productcategory import ProductCategory


class ProductCategorySerializer(BaseSerializer):

    class Meta:
        model = ProductCategory
        fields = "__all__"
