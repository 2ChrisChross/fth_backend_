from decimal import Decimal, InvalidOperation

from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import URLValidator
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings

from shared.map_pins import BOTH, blank
from shared.models import User
from shared.registration import PHONE_IN_USE_MESSAGE, phone_number_in_use
from shared.verification_codes import CODE_INPUT_MAX_LENGTH, normalize_code

from .tokens import FarmerRefreshToken, token_matches_password


class FarmerProfileSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(read_only=True)
    username = serializers.CharField(max_length=150, required=False)
    first_name = serializers.CharField(max_length=255, required=False)
    middle_name = serializers.CharField(
        max_length=255, required=False, allow_blank=True, allow_null=True
    )
    last_name = serializers.CharField(max_length=255, required=False)
    phone_number = serializers.SerializerMethodField()
    is_verified = serializers.IntegerField(read_only=True)
    preferred_area_unit = serializers.CharField(read_only=True)
    farm = serializers.SerializerMethodField()
    new_password = serializers.CharField(
        write_only=True, required=False, trim_whitespace=False
    )

    def get_phone_number(self, user):
        phone = user.phone_numbers.order_by("phone_id").first()
        return phone.mobile_number if phone else None

    def get_farm(self, user):
        farm = user.farms.filter(deleted_at__isnull=True).order_by("farm_id").first()
        if farm is None:
            return None
        address = farm.address
        return {
            "farm_id": farm.farm_id,
            "farm_size_hectares": farm.farm_size_hectares,
            "address": (
                {
                    "street_address": address.street_address,
                    "barangay": address.barangay,
                    "municipality_city": address.municipality_city,
                    "province": address.province,
                    "postal_code": address.postal_code,
                    "country": address.country,
                    "gps_coordinates": address.gps_coordinates,
                }
                if address
                else None
            ),
        }

    def validate_username(self, value):
        if (
            User.objects.filter(username=value)
            .exclude(user_id=self.instance.user_id)
            .exists()
        ):
            raise serializers.ValidationError("This username is already in use.")
        return value

    def validate_new_password(self, value):
        validate_password(value, user=self.instance)
        return value

    def update(self, instance, validated_data):
        new_password = validated_data.pop("new_password", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        update_fields = list(validated_data)
        if new_password:
            instance.password_hash = make_password(new_password)
            update_fields.append("password_hash")
        if update_fields:
            instance.save(update_fields=update_fields)
        return instance


class FarmerLoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True)


class FarmerCodeRequestSerializer(serializers.Serializer):
    phone_number = serializers.CharField(max_length=255)
    first_name = serializers.CharField(max_length=255)
    last_name = serializers.CharField(max_length=255)
    purpose = serializers.ChoiceField(choices=("verification", "recovery"))


class FarmerCodeRecoverySerializer(serializers.Serializer):
    phone_number = serializers.CharField(max_length=255)
    verification_code = serializers.CharField(
        max_length=CODE_INPUT_MAX_LENGTH, write_only=True
    )

    def validate_verification_code(self, value):
        # Farmer codes are always hashed, so typing differences can be undone.
        return normalize_code(value)


class FarmerTokenRefreshSerializer(TokenRefreshSerializer):
    token_class = FarmerRefreshToken

    def validate(self, attrs):
        from .authentication import get_active_farmer

        try:
            refresh = self.token_class(attrs["refresh"])
            user_id = refresh[api_settings.USER_ID_CLAIM]
        except (KeyError, TokenError, TypeError) as exc:
            raise InvalidToken("Token is invalid.") from exc

        user = get_active_farmer(user_id)
        if user is None or not token_matches_password(refresh, user):
            raise InvalidToken("Token is not for an active farmer account.")
        # simplejwt's default validate looks the user up in Django's auth user
        # table, which does not hold farmers, so rotate the token here.
        data = {"access": str(refresh.access_token)}
        if api_settings.ROTATE_REFRESH_TOKENS:
            # The old token works once, as for Buyers and Movers
            # (shared/account_api.py RefreshView).
            refresh.blacklist()
            refresh.set_jti()
            refresh.set_exp()
            refresh.set_iat()
            refresh.outstand()
            data["refresh"] = str(refresh)
        return data


class FarmerRegistrationSerializer(serializers.Serializer):
    phonenumber = serializers.RegexField(r"^\+?[0-9\s().-]{7,25}$", max_length=25)
    username = serializers.RegexField(r"^[A-Za-z0-9_.-]+$", max_length=150)
    password = serializers.CharField(write_only=True)
    firstname = serializers.CharField(max_length=255)
    lastname = serializers.CharField(max_length=255)
    region = serializers.CharField(max_length=255)
    province = serializers.CharField(max_length=255)
    municipality = serializers.CharField(max_length=255)
    baranggay = serializers.CharField(max_length=255)
    # The house number and street may be left out (capstone ticket 46).
    house_number = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    street = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    postal_code = serializers.RegexField(
        r"^[A-Za-z0-9][A-Za-z0-9 -]{2,19}$", max_length=20
    )
    farm_size = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
        error_messages={"invalid": "Enter a valid number."},
    )
    farm_region = serializers.CharField(max_length=255)
    farm_province = serializers.CharField(max_length=255)
    farm_municipality = serializers.CharField(max_length=255)
    farm_barangay = serializers.CharField(max_length=255)
    farm_house_number = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    farm_street = serializers.CharField(
        max_length=255, required=False, allow_blank=True, default=""
    )
    farm_postal_code = serializers.RegexField(
        r"^[A-Za-z0-9][A-Za-z0-9 -]{2,19}$", max_length=20
    )
    role = serializers.CharField(required=False, allow_blank=True)
    middle_name = serializers.CharField(required=False, allow_blank=True)
    midle_name = serializers.CharField(required=False, allow_blank=True)
    middlename = serializers.CharField(required=False, allow_blank=True)
    language = serializers.CharField(required=False, allow_blank=True)
    preferred_language = serializers.CharField(required=False, allow_blank=True)
    onboarding_status = serializers.CharField(required=False, allow_blank=True)

    payment_method = serializers.CharField(required=False, allow_blank=True)
    preferred_payment_method = serializers.CharField(required=False, allow_blank=True)
    municipality_city = serializers.CharField(required=False, allow_blank=True)
    barangay = serializers.CharField(required=False, allow_blank=True)
    country = serializers.CharField(required=False, allow_blank=True)
    farm_country = serializers.CharField(required=False, allow_blank=True)
    personal_gps_coordinates = serializers.CharField(
        max_length=255, required=False, allow_blank=True, allow_null=True
    )
    farm_gps_coordinates = serializers.CharField(
        max_length=255, required=False, allow_blank=True, allow_null=True
    )
    # No map pin, said explicitly (capstone ticket 48): the pin field left
    # out or blank. Province, town and barangay are still required.
    personal_no_pin = serializers.BooleanField(required=False, default=False)
    farm_no_pin = serializers.BooleanField(required=False, default=False)
    documents = serializers.JSONField(required=False, allow_null=True)
    document_types = serializers.JSONField(required=False, allow_null=True)
    document_type = serializers.JSONField(required=False, allow_null=True)
    document_1 = serializers.CharField(required=False, allow_blank=True)
    document_2 = serializers.CharField(required=False, allow_blank=True)
    document_3 = serializers.CharField(required=False, allow_blank=True)
    document_4 = serializers.CharField(required=False, allow_blank=True)

    def validate_phonenumber(self, value):
        if phone_number_in_use(value):
            raise serializers.ValidationError(PHONE_IN_USE_MESSAGE)
        return value

    def validate_farm_size(self, value):
        try:
            farm_size = Decimal(value)
        except InvalidOperation, TypeError, ValueError:
            raise serializers.ValidationError("Enter a valid number.")
        if not farm_size.is_finite():
            raise serializers.ValidationError("Enter a valid number.")
        return farm_size

    def validate(self, attrs):
        if attrs.get("role") != "Farmer":
            raise serializers.ValidationError({"role": ["Must be Farmer."]})
        both = {
            f"{prefix}_address": [BOTH]
            for prefix in ("personal", "farm")
            if attrs.get(f"{prefix}_no_pin")
            and not blank(attrs.get(f"{prefix}_gps_coordinates"))
        }
        if both:
            raise serializers.ValidationError(both)

        document_urls = attrs.get("documents")
        if document_urls is None:
            document_urls = [
                attrs.get(f"document_{index}") or "" for index in range(1, 5)
            ]
        if isinstance(document_urls, str):
            document_urls = [document_urls]
        if not isinstance(document_urls, list):
            raise serializers.ValidationError(
                {"documents": ["Provide a list of document URLs."]}
            )
        document_urls = [
            str(url).strip()
            for url in document_urls
            if url is not None and str(url).strip()
        ]
        if len(document_urls) < 4:
            raise serializers.ValidationError(
                {"documents": ["Provide at least four document URLs."]}
            )
        validate_url = URLValidator(schemes=("http", "https"))
        for index, url in enumerate(document_urls[:4], start=1):
            try:
                validate_url(url)
            except DjangoValidationError as exc:
                raise serializers.ValidationError(
                    {
                        "documents": [
                            f"Document {index} must be a valid HTTP or HTTPS URL."
                        ]
                    }
                ) from exc
        attrs["document_urls"] = document_urls

        document_type_names = attrs.get("document_types")
        if document_type_names is None and attrs.get("document_type") is not None:
            document_type_names = attrs["document_type"]
        if document_type_names is None:
            document_type_names = [
                "Utility Bills",
                "Valid_ID",
                "Owner_Address",
                "Farm_Ownership",
            ]
        if isinstance(document_type_names, str):
            document_type_names = [document_type_names]
        if not isinstance(document_type_names, list):
            raise serializers.ValidationError(
                {"document_types": ["Provide a list of document types."]}
            )
        document_type_names = [
            str(item).strip() for item in document_type_names if str(item).strip()
        ]
        allowed_document_types = {
            "Utility Bills",
            "Valid_ID",
            "Owner_Address",
            "Farm_Ownership",
        }
        invalid_document_types = [
            item for item in document_type_names if item not in allowed_document_types
        ]
        if invalid_document_types:
            raise serializers.ValidationError(
                {"document_types": ["Select a supported document type."]}
            )
        default_document_types = [
            "Utility Bills",
            "Valid_ID",
            "Owner_Address",
            "Farm_Ownership",
        ]
        attrs["document_type_names"] = (
            document_type_names + default_document_types[len(document_type_names) :]
        )[:4]
        return attrs
