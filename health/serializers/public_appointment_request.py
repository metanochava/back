from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from django_resaas.fields.phone import normalize_phone, validate_phone as validate_phone_number


class PublicAppointmentRequestSerializer(serializers.Serializer):
    """What a visitor sends from the public site. Entity, status and the end
    time are never fields: they come from the Origin and the doctor's
    schedule (public_booking_service). The branch may be chosen, among the
    Origin's Entity's branches only."""

    doctor = serializers.CharField()
    # the branch chosen on the site (optional; one of the clinic's - checked
    # by public_booking_service against the Origin's Entity)
    branch = serializers.CharField(required=False, allow_blank=True)
    date = serializers.DateField()
    time = serializers.RegexField(r"^\d{2}:\d{2}$")
    name = serializers.CharField(max_length=150, trim_whitespace=True)
    phone = serializers.CharField(max_length=30, trim_whitespace=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    # the id of one of the doctor's specialties (hr.Specialty); the title is stored
    specialty = serializers.CharField(max_length=64, required=False, allow_blank=True)
    reason = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    # honeypot: hidden in the form, so only bots fill it in
    website = serializers.CharField(required=False, allow_blank=True)

    def validate_phone(self, value):
        # same rule as the model field (E.164 after removing spaces and separators)
        value = normalize_phone(value)
        try:
            validate_phone_number(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages)
        return value
