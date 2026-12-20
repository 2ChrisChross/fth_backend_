"""The Farmer API for Proposed Crop Types (capstone ticket 43):
``GET`` and ``POST crop-types/proposals/``. The rules are in
``farmers/crop_type_proposals.py``."""

from rest_framework.response import Response

from .crop_type_proposals import (
    AlreadyNamed,
    ProposalInput,
    proposal_data,
    proposals_of,
    propose,
)
from .crop_type_proposals import crop_type_data as known_crop_type
from .marketplace import FarmerView


class CropTypeProposalsView(FarmerView):
    def get(self, request):
        return Response(
            [proposal_data(crop_type) for crop_type in proposals_of(request.user)]
        )

    def post(self, request):
        serializer = ProposalInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            crop_type = propose(request.user, data["crop_name"], data["category"])
        except AlreadyNamed as known:
            return Response(
                {"detail": str(known), "crop_type": known_crop_type(known.crop_type)},
                status=409,
            )
        return Response(proposal_data(crop_type), status=201)
