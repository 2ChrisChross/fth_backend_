from django.db import transaction
from django.utils import timezone

from shared import code_requests
from shared.audit import _log_audit_change, log_staff_audit_change
from shared.code_requests import CodeRequestConflict, CodeRequestValidationError
from shared.enums import enum_rows
from shared.models import ElectronicDocument, User
from shared.notifications import Kind, notify
from shared.registration import resolve_enum_order_id

from .models import FarmerDocumentRequest

# The Farmer workflows' errors are the Code Request workflow's (one family,
# so a page catches the same errors whichever step it runs).
FarmerWorkflowConflict = CodeRequestConflict
FarmerWorkflowValidationError = CodeRequestValidationError


def pending_document_requests(user):
    return FarmerDocumentRequest.objects.filter(
        user=user, status=FarmerDocumentRequest.Status.PENDING
    )


def ensure_no_pending_document_requests(farmer):
    if pending_document_requests(farmer).exists():
        raise FarmerWorkflowConflict(
            "The farmer has unanswered document requests. "
            "They must submit the documents or the requests must be revoked."
        )


FARMER_DOCUMENT_TYPES = (
    "Utility Bills",
    "Valid_ID",
    "Owner_Address",
    "Farm_Ownership",
    "Birth_Certificate",
    "National_ID",
    "NBI_Clearance",
)


def document_type_choices():
    """(ordering, label) for the farmer registration document types."""
    return [
        (ordering, value.replace("_", " "))
        for ordering, value in enum_rows("document_type", FARMER_DOCUMENT_TYPES)
    ]


def _document_request_snapshot(doc_request):
    return {
        "status": doc_request.status,
        "doc_type": doc_request.doc_type,
        "message": doc_request.message,
    }


def request_farmer_documents(user_id, staff_user, doc_types, message, request=None):
    message = (message or "").strip()
    if not message:
        raise FarmerWorkflowValidationError(
            "A message explaining why the documents are needed is required."
        )
    try:
        doc_types = list(dict.fromkeys(int(value) for value in doc_types))
    except TypeError, ValueError:
        raise FarmerWorkflowValidationError("Choose valid document types.")
    if not doc_types:
        raise FarmerWorkflowValidationError("Choose at least one document type.")
    valid = {ordering for ordering, _ in document_type_choices()}
    if any(value not in valid for value in doc_types):
        raise FarmerWorkflowValidationError("Choose valid document types.")

    with transaction.atomic():
        farmer = User.objects.select_for_update().get(
            user_id=user_id, deleted_at__isnull=True
        )
        farmer_role_id = resolve_enum_order_id("role", "Farmer")
        if farmer_role_id is None or farmer.role != farmer_role_id:
            raise FarmerWorkflowConflict(
                "Documents can only be requested from farmer accounts."
            )
        already = set(
            pending_document_requests(farmer).values_list("doc_type", flat=True)
        )
        created = []
        for doc_type in doc_types:
            if doc_type in already:
                continue
            doc_request = FarmerDocumentRequest.objects.create(
                user=farmer,
                doc_type=doc_type,
                message=message,
                requested_by=staff_user,
            )
            log_staff_audit_change(
                staff_user=staff_user,
                user=farmer,
                action_type="DOCUMENT_REQUESTED",
                target_table="FARMER_DOCUMENT_REQUESTS",
                target_id=doc_request.request_id,
                old_values={},
                new_values={
                    **_document_request_snapshot(doc_request),
                    "reason": message,
                },
                request=request,
            )
            created.append(doc_request)
        if not created:
            raise FarmerWorkflowConflict(
                "Those documents have already been requested from this farmer."
            )
        notify(
            farmer,
            Kind.DOCUMENTS_REQUESTED,
            "More documents are needed",
            message,
            {"request_ids": [item.request_id for item in created]},
            email=True,
        )
    return created


def revoke_farmer_document_request(request_id, staff_user, reason, request=None):
    reason = (reason or "").strip()
    if not reason:
        raise FarmerWorkflowValidationError("A reason is required to revoke a request.")
    with transaction.atomic():
        doc_request = (
            FarmerDocumentRequest.objects.select_for_update()
            .select_related("user")
            .get(request_id=request_id)
        )
        if doc_request.status != FarmerDocumentRequest.Status.PENDING:
            raise FarmerWorkflowConflict("Only pending requests can be revoked.")
        old = _document_request_snapshot(doc_request)
        doc_request.status = FarmerDocumentRequest.Status.REVOKED
        doc_request.revoked_at = timezone.now()
        doc_request.revoked_by = staff_user
        doc_request.revoke_reason = reason
        doc_request.save(
            update_fields=["status", "revoked_at", "revoked_by", "revoke_reason"]
        )
        log_staff_audit_change(
            staff_user=staff_user,
            user=doc_request.user,
            action_type="DOCUMENT_REQUEST_REVOKED",
            target_table="FARMER_DOCUMENT_REQUESTS",
            target_id=doc_request.request_id,
            old_values=old,
            new_values={**_document_request_snapshot(doc_request), "reason": reason},
            request=request,
        )
    return doc_request


def submit_farmer_document(request_id, farmer, file_url, request=None, upload=None):
    file_url = (file_url or "").strip()
    if upload is None and not file_url.lower().startswith(("http://", "https://")):
        raise FarmerWorkflowValidationError("Provide a valid HTTP or HTTPS file URL.")
    with transaction.atomic():
        doc_request = FarmerDocumentRequest.objects.select_for_update().get(
            request_id=request_id, user=farmer
        )
        if doc_request.status != FarmerDocumentRequest.Status.PENDING:
            raise FarmerWorkflowConflict("This request is no longer pending.")
        old = _document_request_snapshot(doc_request)
        document = ElectronicDocument.objects.create(
            user=farmer,
            doc_title=f"Requested document {doc_request.request_id}",
            doc_type=doc_request.doc_type,
            file_url=None if upload else file_url,
            date_time_uploaded=timezone.now(),
            **(upload or {}),
        )
        doc_request.status = FarmerDocumentRequest.Status.SUBMITTED
        doc_request.submitted_at = timezone.now()
        doc_request.document = document
        doc_request.save(update_fields=["status", "submitted_at", "document"])
        _log_audit_change(
            user=farmer,
            action_type="DOCUMENT_SUBMITTED",
            target_table="FARMER_DOCUMENT_REQUESTS",
            target_id=doc_request.request_id,
            old_values=old,
            new_values=_document_request_snapshot(doc_request),
            request=request,
        )
    return doc_request


# A Farmer's Code Request steps run in the one Code Request workflow
# (shared/code_requests.py, architecture ticket 11); these keep their names.


def review_farmer_code_request(
    request_id, staff_user, decision, reason="", request=None
):
    return code_requests.review(
        code_requests.FARMERS, request_id, staff_user, decision, reason, request
    )


def issue_farmer_code(request_id, staff_user, request=None, reissue=False):
    return code_requests.issue(
        code_requests.FARMERS, request_id, staff_user, request, reissue=reissue
    )


def mark_farmer_code_mailed(request_id, staff_user, request=None):
    return code_requests.mark_mailed(
        code_requests.FARMERS, request_id, staff_user, request
    )


def manually_verify_farmer(user_id, staff_user, reason, request=None):
    return code_requests.verify_by_hand(
        code_requests.FARMERS, staff_user, reason, user_id=user_id, request=request
    )
