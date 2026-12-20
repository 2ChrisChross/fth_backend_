from rest_framework import serializers

from .map_pins import BOTH, blank


class AddressInputSerializer(serializers.Serializer):
    # The house number and street may be left out (capstone ticket 46).
    street_address = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    barangay = serializers.CharField(max_length=255)
    municipality_city = serializers.CharField(max_length=255)
    province = serializers.CharField(max_length=255)
    postal_code = serializers.CharField(max_length=20)
    country = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default="Philippines"
    )
    gps_coordinates = serializers.CharField(
        max_length=255, required=False, allow_blank=True, allow_null=True
    )
    # No map pin, said explicitly (capstone ticket 48); V2 registration then
    # checks the place without a pin.
    no_pin = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        if attrs["no_pin"] and not blank(attrs.get("gps_coordinates")):
            raise serializers.ValidationError(BOTH)
        return attrs


class RegistrationDocumentInputSerializer(serializers.Serializer):
    type = serializers.CharField(max_length=100)
    url = serializers.CharField(max_length=500)

    def validate_type(self, value):
        return value.strip().lower().replace(" ", "_")

    def validate_url(self, value):
        return value.strip()
