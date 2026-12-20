"""The Account holder's map pins (capstone ticket 48), mounted under each
role's API by map_pin_patterns(authentication): /api/<role>/map-pins/.

GET lists the Account's addresses (``addresses``: home, Farms, Business,
company, each with ``has_pin`` and ``needed``) and the ones a distance still
waits for (``needed``). POST ``{"address_id", "gps_coordinates": "lat, lng"}``
adds the pin to one of them that has none; it must fall in that address's
barangay, town and province. Changing a pin that is there is not done here
(a Farm's address is edited with ``PATCH farms/{id}/``)."""

from django.http import Http404
from django.urls import path
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .map_pins import PinError, account_addresses, add_pin, needed_pins
from .models import Address


def map_pins_data(user):
    return {
        "addresses": account_addresses(user),
        "needed": [item.data() for item in needed_pins(user)],
    }


class AddPinInput(serializers.Serializer):
    address_id = serializers.IntegerField(min_value=1)
    gps_coordinates = serializers.CharField(max_length=255)


class MapPinsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(map_pins_data(request.user))

    def post(self, request):
        serializer = AddPinInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        address_id = serializer.validated_data["address_id"]
        if not any(
            item["address_id"] == address_id for item in account_addresses(request.user)
        ):
            raise Http404
        try:
            add_pin(
                Address.objects.get(pk=address_id),
                serializer.validated_data["gps_coordinates"],
            )
        except PinError as error:
            return Response({"gps_coordinates": [str(error)]}, status=400)
        return Response(map_pins_data(request.user))


def map_pin_patterns(authentication):
    return [
        path(
            "map-pins/",
            MapPinsView.as_view(authentication_classes=[authentication]),
            name="map_pins",
        )
    ]
