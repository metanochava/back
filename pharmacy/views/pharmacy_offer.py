from django_resaas.views import BaseAPIView, registerView

from pharmacy.models.pharmacy_offer import PharmacyOffer
from pharmacy.serializers.pharmacy_offer import PharmacyOfferSerializer


@registerView("pharmacyoffers")
class PharmacyOfferAPIView(BaseAPIView):
    queryset = PharmacyOffer.objects.all()
    serializer_class = PharmacyOfferSerializer
