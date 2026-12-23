import json

from django.core.paginator import Paginator
from django.db import connection
from django.db.models import Count, Exists, F, OuterRef, Prefetch, Q, Subquery
from django.db.models.functions import Coalesce
from django.urls import reverse

from businesses.models import BulkBuyer
from farmers.crop_stages import NOT_REPORTED
from farmers.models import Farm, FarmerCodeRequest
from movers.models import Mover, Vehicle
from shared.enums import enum_rows
from shared.models import (
    AccountCodeRequest,
    Address,
    AuditLog,
    ElectronicDocument,
    PhoneNumber,
    User,
)
from shared.registration import resolve_enum_order_id

from .audit_entries import describe
from .filters import apply_date_filter, apply_farm_filters
from .lists import (
    CONDITION_TONES,
    VEHICLE_CONDITIONS,
    condition_label,
    verified_label,
    verified_tone,
)

DASHBOARD_PAGE_SIZE = 50


def audit_log_reason(log):
    try:
        values = json.loads(log.new_values or "{}")
    except TypeError, ValueError:
        return ""
    reason = values.get("reason") if isinstance(values, dict) else None
    return str(reason) if reason else ""


def database_ready_for_dashboard():
    required_models = (
        User,
        FarmerCodeRequest,
        PhoneNumber,
        Farm,
        Address,
        ElectronicDocument,
        Vehicle,
        BulkBuyer,
        AuditLog,
    )
    required_tables = {model._meta.db_table.casefold() for model in required_models}
    try:
        existing_tables = {
            name.casefold() for name in connection.introspection.table_names()
        }
        return required_tables.issubset(existing_tables)
    except Exception:
        return False


def calendar_status_labels():
    """Map stored calendar_status ordering -> label from ENUMERATED_VALUES."""
    return {
        ordering: value.replace("_", " ")
        for ordering, value in enum_rows("calendar_status")
    }


HARVEST_OR_LATER_STAGES = {
    "harvesting",
    "packing",
    "ready for delivery",
    "delivered",
}


def stage_has_stock(stage):
    """Stock only exists once a crop reaches the harvesting stage."""
    return str(stage).strip().lower() in HARVEST_OR_LATER_STAGES


def farm_crops_with_stage(crops, labels=None):
    """Attach `.stage` to prefetched crops: the Crop Stage the Farmer reported.

    Nothing is worked out from dates (ticket 07); a Crop whose Farmer has not
    reported a stage shows "Not reported".
    """
    labels = calendar_status_labels() if labels is None else labels
    rows = []
    for crop in crops:
        calendars = sorted(crop.calendars.all(), key=lambda cal: cal.calendar_id)
        latest = calendars[-1] if calendars else None
        if latest is None:
            crop.stage = "No calendar"
        else:
            crop.stage = labels.get(latest.calendar_status, NOT_REPORTED)
        crop.show_stock = stage_has_stock(crop.stage)
        rows.append(crop)
    return rows


def farmer_users():
    """The Farmer Accounts Staff work with: a deleted one (``deleted_at``,
    kept since soft deletes ticket 01) is not among them."""
    farmer_role_id = resolve_enum_order_id("role", "Farmer")
    if farmer_role_id is None:
        return User.objects.none()
    return User.objects.filter(role=farmer_role_id, deleted_at__isnull=True)


def buyer_businesses():
    """The Buyers' Businesses Staff work with, as ``farmer_users`` for
    Farmers (soft deletes ticket 02): not removed (``date_time_deleted``),
    and not of a deleted Account. One with no Account on record stays."""
    return BulkBuyer.objects.filter(
        date_time_deleted__isnull=True, user__deleted_at__isnull=True
    )


def mover_companies():
    """The Movers Staff work with, as ``farmer_users`` for Farmers (soft
    deletes ticket 02): not removed (``date_time_deleted``), and not run by
    a deleted Account. One with no Mover Manager on record stays."""
    return Mover.objects.filter(
        date_time_deleted__isnull=True, user__deleted_at__isnull=True
    )


def dashboard_url(section):
    route_names = {
        "farmers": "farmers:dashboard",
        "businesses": "businesses:dashboard",
        "movers": "movers:dashboard",
    }
    if section == "audit_logs":
        return reverse("dashboard_audit_logs")
    return reverse(route_names.get(section, "farmers:dashboard"))


def format_person_name(first_name=None, middle_name=None, last_name=None):
    first = (first_name or "").strip()
    middle = (middle_name or "").strip()
    last = (last_name or "").strip()

    if last and first:
        return f"{last}, {first}{' ' + middle if middle else ''}"
    if last:
        return last
    if first:
        return first + (f" {middle}" if middle else "")
    if middle:
        return middle
    return "-"


def full_name(user, empty="Unnamed"):
    """An Account's name as people say it: "Ana Dela Cruz"."""
    if user is None:
        return empty
    parts = (
        (getattr(user, part, None) or "").strip()
        for part in ("first_name", "middle_name", "last_name")
    )
    return " ".join(part for part in parts if part) or empty


def verified_filter(prefix=""):
    """Q objects for each Verified status chip, on ``<prefix>is_verified``."""
    field = f"{prefix}is_verified"
    return {
        "pending": Q(**{field: 0}) | Q(**{f"{field}__isnull": True}),
        "verified": Q(**{f"{field}__in": [1, True, "1"]}),
        "approved": Q(**{f"{field}__in": [1, True, "1"]}),
        "rejected": Q(**{field: 2}),
    }


def first_code_request(kind, user_field="user_id"):
    """When an Account first asked for a code: when it registered, for
    Accounts with no other record of it."""
    if kind == "farmers":
        requests = FarmerCodeRequest.objects.filter(user_id=OuterRef(user_field))
    else:
        requests = AccountCodeRequest.objects.filter(
            user_id=OuterRef(user_field), kind=kind
        )
    return Subquery(requests.order_by("requested_at").values("requested_at")[:1])


def by_created(sort_field, key):
    """Order newest or oldest first; rows with no known date go last."""
    created = F("dashboard_created_at")
    if sort_field == "oldest":
        return [created.asc(nulls_last=True), key]
    return [created.desc(nulls_last=True), f"-{key}"]


def _mover_rows(
    query, sort_field, descending, status_filter, page_number, page_size, filters
):
    """One row per Mover with its Vehicles inside (ticket 15)."""
    active_vehicles = Vehicle.objects.filter(
        mover_id=OuterRef("mover_id"), deleted_at__isnull=True
    )
    movers = (
        mover_companies()
        .select_related("user")
        .annotate(
            dashboard_created_at=Coalesce(
                "date_time_created", first_code_request("movers")
            ),
            driver_count=Count(
                "drivers", filter=Q(drivers__deleted_at__isnull=True), distinct=True
            ),
        )
        .prefetch_related(
            Prefetch(
                "vehicles",
                queryset=Vehicle.objects.filter(deleted_at__isnull=True).order_by(
                    "plate_number", "vehicle_id"
                ),
                to_attr="active_vehicles",
            )
        )
    )
    chips = verified_filter("user__")
    if status_filter in chips:
        movers = movers.filter(chips[status_filter])
    if query:
        movers = movers.filter(
            Q(mover_name__icontains=query)
            | Q(contact_phone__icontains=query)
            | Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(user__username__icontains=query)
            | Q(Exists(active_vehicles.filter(plate_number__icontains=query)))
        )
    vehicles = active_vehicles
    if filters.get("condition") == "pending":
        vehicles = vehicles.filter(
            Q(current_health_status=0) | Q(current_health_status__isnull=True)
        )
    elif filters.get("condition"):
        number = {key: value for key, value, _label in VEHICLE_CONDITIONS}.get(
            filters["condition"]
        )
        vehicles = vehicles.filter(current_health_status=number)
    if filters.get("body_type"):
        vehicles = vehicles.filter(body_type=int(filters["body_type"]))
    if filters.get("refrigerated") in ("0", "1"):
        vehicles = vehicles.filter(is_refrigerated=int(filters["refrigerated"]))
    if filters.get("min_capacity") is not None:
        vehicles = vehicles.filter(max_weight_capacity_kg__gte=filters["min_capacity"])
    if filters.get("max_capacity") is not None:
        vehicles = vehicles.filter(max_weight_capacity_kg__lte=filters["max_capacity"])
    if vehicles is not active_vehicles:
        movers = movers.filter(Exists(vehicles))
    movers = apply_date_filter(movers, "dashboard_created_at", filters)
    if sort_field in ("newest", "oldest"):
        movers = movers.order_by(*by_created(sort_field, "mover_id"))
    else:
        prefix = "-" if descending else ""
        movers = movers.order_by(f"{prefix}mover_name", "mover_id")
    movers, page_obj = _paginate_queryset(movers, page_number, page_size)
    rows = []
    for mover in movers:
        manager = mover.user
        verified = getattr(manager, "is_verified", None)
        rows.append(
            {
                "id": mover.mover_id,
                "entity": mover,
                "name": mover.mover_name or "Unnamed Mover",
                "manager": manager,
                "manager_name": full_name(manager, "No Mover Manager"),
                "status_label": verified_label(verified),
                "status_tone": verified_tone(verified),
                "vehicles": [
                    {
                        "plate": vehicle.plate_number or "No plate",
                        "model": vehicle.truck_model or "",
                        "condition": condition_label(vehicle.current_health_status),
                        "tone": CONDITION_TONES.get(
                            int(vehicle.current_health_status or 0)
                        ),
                    }
                    for vehicle in mover.active_vehicles
                ],
                "driver_count": mover.driver_count,
                "created_at": mover.dashboard_created_at,
            }
        )
    return _page_result(rows, page_obj)


def _paginate_queryset(queryset, page_number, page_size):
    if page_number is None:
        return queryset, None
    page_obj = Paginator(queryset, page_size).get_page(page_number)
    return page_obj.object_list, page_obj


def _page_result(rows, page_obj):
    return (rows, page_obj) if page_obj is not None else rows


def build_dashboard_rows(
    section,
    query,
    sort_field=None,
    sort_dir="asc",
    status_filter="all",
    page_number=None,
    page_size=DASHBOARD_PAGE_SIZE,
    filters=None,
):
    filters = filters or {}
    sort_field = sort_field or "last_name"
    sort_dir = sort_dir if sort_dir in {"asc", "desc"} else "asc"
    status_filter = status_filter or "all"
    descending = sort_dir == "desc"

    def order_value(*fields):
        return [f"-{field}" if descending else field for field in fields]

    if section == "farmers":
        creation_date_query = (
            AuditLog.objects.filter(
                target_table="USERS",
                target_id=OuterRef("user_id"),
                action_type="CREATE",
            )
            .order_by("created_at")
            .values("created_at")[:1]
        )
        users = (
            farmer_users()
            .annotate(
                dashboard_created_at=Coalesce(
                    Subquery(creation_date_query), first_code_request("farmers")
                )
            )
            .select_related("personal_address")
            .prefetch_related(
                Prefetch(
                    "phone_numbers",
                    queryset=PhoneNumber.objects.order_by("phone_id"),
                ),
                Prefetch(
                    "farms",
                    queryset=Farm.objects.select_related("address").order_by("farm_id"),
                ),
            )
        )
        if sort_field == "verification":
            users = users.order_by(
                *order_value(
                    "is_verified", "last_name", "first_name", "middle_name", "user_id"
                )
            )
        elif sort_field == "farm_size":
            users = users.order_by(
                *order_value(
                    "farms__farm_size_hectares",
                    "last_name",
                    "first_name",
                    "middle_name",
                    "user_id",
                )
            )
        elif sort_field in ("newest", "oldest"):
            users = users.order_by(*by_created(sort_field, "user_id"))
        else:
            users = users.order_by(
                *order_value("last_name", "first_name", "middle_name", "user_id")
            )

        chips = verified_filter()
        if status_filter in chips:
            users = users.filter(chips[status_filter])

        if query:
            users = users.filter(
                Q(first_name__icontains=query)
                | Q(middle_name__icontains=query)
                | Q(last_name__icontains=query)
                | Q(phone_numbers__mobile_number__icontains=query)
                | Q(farms__address__municipality_city__icontains=query)
                | Q(farms__address__barangay__icontains=query)
            ).distinct()

        if any(
            filters.get(name)
            for name in ("province", "municipality", "barangay", "crop", "farm_size")
        ):
            matching_farms = apply_farm_filters(
                Farm.objects.filter(
                    user_id=OuterRef("user_id"), deleted_at__isnull=True
                ),
                filters,
            )
            users = users.filter(Exists(matching_farms))
        users = apply_date_filter(users, "dashboard_created_at", filters)
        users, page_obj = _paginate_queryset(users, page_number, page_size)
        rows = []
        for user in users:
            phone = next(iter(user.phone_numbers.all()), None)
            farm = next(iter(user.farms.all()), None)
            address = farm.address if farm and farm.address else None
            rows.append(
                {
                    "id": user.user_id,
                    "entity": user,
                    "name": full_name(user),
                    "phone": phone.mobile_number if phone else "-",
                    "farm_size": farm.farm_size_hectares if farm else "-",
                    "location": ", ".join(
                        part
                        for part in [
                            address.street_address if address else None,
                            address.barangay if address else None,
                            address.municipality_city if address else None,
                            address.province if address else None,
                        ]
                        if part
                    )
                    or "-",
                    "status_value": int(user.is_verified or 0),
                    "status_label": verified_label(user.is_verified),
                    "status_tone": verified_tone(user.is_verified),
                    "created_at": user.dashboard_created_at,
                }
            )
        return _page_result(rows, page_obj)

    if section == "movers":
        return _mover_rows(
            query,
            sort_field,
            descending,
            status_filter,
            page_number,
            page_size,
            filters,
        )

    if section == "businesses":
        creation_date_query = (
            AuditLog.objects.filter(
                target_table__in=["BULK_BUYERS", "BUSINESSES"],
                target_id=OuterRef("business_id"),
                action_type="CREATE",
            )
            .order_by("created_at")
            .values("created_at")[:1]
        )
        bulk_buyers = (
            buyer_businesses()
            .select_related("user", "address")
            .annotate(
                dashboard_created_at=Coalesce(
                    "date_time_created",
                    Subquery(creation_date_query),
                    first_code_request("businesses"),
                )
            )
        )
        if sort_field == "status":
            bulk_buyers = bulk_buyers.order_by(
                *order_value("user__is_verified", "business_name", "user__last_name")
            )
        elif sort_field in ("newest", "oldest"):
            bulk_buyers = bulk_buyers.order_by(*by_created(sort_field, "business_id"))
        elif sort_field == "owner":
            bulk_buyers = bulk_buyers.order_by(
                *order_value("user__last_name", "user__first_name", "business_name")
            )
        else:
            bulk_buyers = bulk_buyers.order_by(
                *order_value("business_name", "user__last_name", "user__first_name")
            )

        # A Business is Verified exactly when its Buyer's Account is.
        chips = verified_filter("user__")
        if status_filter in chips:
            bulk_buyers = bulk_buyers.filter(chips[status_filter])
        if query:
            bulk_buyers = bulk_buyers.filter(
                Q(business_name__icontains=query)
                | Q(registration_number__icontains=query)
                | Q(user__first_name__icontains=query)
                | Q(user__last_name__icontains=query)
            )

        for name, field in (
            ("province", "address__province"),
            ("municipality", "address__municipality_city"),
            ("barangay", "address__barangay"),
        ):
            if filters.get(name):
                bulk_buyers = bulk_buyers.filter(**{f"{field}__iexact": filters[name]})
        bulk_buyers = apply_date_filter(bulk_buyers, "dashboard_created_at", filters)
        bulk_buyers, page_obj = _paginate_queryset(bulk_buyers, page_number, page_size)
        rows = []
        for bulk_buyer in bulk_buyers:
            owner = bulk_buyer.user
            creation_date = (
                bulk_buyer.date_time_created or bulk_buyer.dashboard_created_at
            )
            rows.append(
                {
                    "id": bulk_buyer.business_id,
                    "entity": bulk_buyer,
                    "name": bulk_buyer.business_name or "Unnamed Business",
                    "owner": full_name(owner, "No Buyer"),
                    "registration_number": bulk_buyer.registration_number or "-",
                    "address": ", ".join(
                        part
                        for part in (
                            getattr(
                                getattr(bulk_buyer, "address", None),
                                "street_address",
                                None,
                            ),
                            getattr(
                                getattr(bulk_buyer, "address", None), "barangay", None
                            ),
                            getattr(
                                getattr(bulk_buyer, "address", None),
                                "municipality_city",
                                None,
                            ),
                            getattr(
                                getattr(bulk_buyer, "address", None), "province", None
                            ),
                        )
                        if part
                    ),
                    "status_value": int(getattr(owner, "is_verified", 0) or 0),
                    "status_label": verified_label(getattr(owner, "is_verified", None)),
                    "status_tone": verified_tone(getattr(owner, "is_verified", None)),
                    "created_at": creation_date,
                }
            )
        return _page_result(rows, page_obj)

    audit_logs = AuditLog.objects.select_related("user", "staff_user")
    if sort_field == "action":
        audit_logs = audit_logs.order_by(*order_value("action_type", "created_at"))
    elif sort_field == "user":
        audit_logs = audit_logs.order_by(
            *order_value("user__last_name", "user__first_name", "created_at")
        )
    else:
        audit_logs = audit_logs.order_by(*order_value("created_at", "log_id"))
    if query:
        audit_logs = audit_logs.filter(
            Q(action_type__icontains=query.replace(" ", "_"))
            | Q(target_table__icontains=query.replace(" ", "_"))
            | Q(new_values__icontains=query)
            | Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(staff_user__username__icontains=query)
        )

    if filters.get("action_type"):
        audit_logs = audit_logs.filter(action_type__icontains=filters["action_type"])
    if filters.get("target_type"):
        audit_logs = audit_logs.filter(target_table__icontains=filters["target_type"])
    audit_logs = apply_date_filter(audit_logs, "created_at", filters)
    audit_logs, page_obj = _paginate_queryset(audit_logs, page_number, page_size)
    audit_logs = list(audit_logs)
    rows = describe(audit_logs, full_name)
    for row, log in zip(rows, audit_logs):
        row["reason"] = audit_log_reason(log)
    return _page_result(rows, page_obj)
