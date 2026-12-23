from urllib.parse import urlsplit

from django.db import connection
from django.db.models.signals import post_delete, post_migrate, post_save
from django.db.transaction import atomic

from .models import Address, ElectronicDocument, EnumeratedValue, PhoneNumber
from .phones import phone_lookup_values

PHONE_IN_USE_MESSAGE = "This phone number is already used by another account."


def phone_number_in_use(value):
    """True when an active Account already holds this number, in any spelling.

    Each Account is identified by a phone number that no other Account uses.
    """
    return PhoneNumber.objects.filter(
        mobile_number__in=phone_lookup_values(value),
        user__isnull=False,
        user__deleted_at__isnull=True,
    ).exists()


# Enumerated values are written only by migrations, so each process remembers
# the ones it has found (performance ticket 01): the lookup ran on every
# request, and hundreds of times in a conversation list. Values not found are
# looked up again each time. Saving or deleting a row through Django, or
# migrating, forgets everything; a change made straight in the database is
# seen after the next restart.
_enum_values = {}  # (alias, type, value) -> ordering number
_enum_columns = {}  # alias -> the ordering column this database has
ENUM_ORDER_COLUMNS = ("order_id", "ordering")  # the legacy name first, as before


def clear_enum_cache(columns=True, **kwargs):
    """Forget the remembered values (and, by default, the column found).
    Also a signal receiver, hence ``**kwargs``."""
    _enum_values.clear()
    if columns:
        _enum_columns.clear()


def _enum_order_column():
    """``order_id`` where the legacy column is still there, else ``ordering``;
    None when neither is. Found once per process instead of trying the legacy
    name, failing and rolling back on every lookup."""
    alias = connection.alias
    if alias not in _enum_columns:
        with atomic(using=alias):
            with connection.cursor() as cursor:
                found = {
                    column.name
                    for column in connection.introspection.get_table_description(
                        cursor, EnumeratedValue._meta.db_table
                    )
                }
        _enum_columns[alias] = next(
            (name for name in ENUM_ORDER_COLUMNS if name in found), None
        )
    return _enum_columns[alias]


def _find_enum_order_id(enum_type, value):
    """``(found, ordering)`` from the database, case-insensitively."""
    try:
        column = _enum_order_column()
    except Exception:
        return False, None
    if column is None:
        try:
            enum = EnumeratedValue.objects.filter(
                type__iexact=str(enum_type), value__iexact=value
            ).first()
        except Exception:
            return False, None
        return enum is not None, enum.ordering if enum is not None else None
    table_name = connection.ops.quote_name(EnumeratedValue._meta.db_table)
    quoted = connection.ops.quote_name(column)
    try:
        with atomic(using=connection.alias):
            with connection.cursor() as cursor:
                cursor.execute(
                    (
                        f"SELECT {quoted} FROM {table_name} "
                        f"WHERE LOWER(type) = LOWER(%s) "
                        f"AND LOWER(value) = LOWER(%s) LIMIT 1"
                    ),
                    [str(enum_type), value],
                )
                row = cursor.fetchone()
    except Exception:
        return False, None
    return (True, row[0]) if row else (False, None)


def resolve_enum_order_id(enum_type, raw_value):
    if raw_value is None:
        return None

    value = str(raw_value).strip()
    if value == "":
        return None

    if value.isdigit():
        return int(value)

    key = (connection.alias, str(enum_type), value)
    if key in _enum_values:
        return _enum_values[key]
    found, ordering = _find_enum_order_id(enum_type, value)
    if found:
        _enum_values[key] = ordering
    return ordering


post_save.connect(clear_enum_cache, sender=EnumeratedValue)
post_delete.connect(clear_enum_cache, sender=EnumeratedValue)
post_migrate.connect(clear_enum_cache)


def street_line(house_number, street):
    """The address's first line from a house number and a street, either of
    which may be left out (capstone ticket 46): "12 Rizal St", "Rizal St",
    "12" or ""."""
    return " ".join(
        part for part in ((house_number or "").strip(), (street or "").strip()) if part
    )


def create_address(data, address_type):
    return Address.objects.create(
        street_address=(data.get("street_address") or "").strip(),
        barangay=data.get("barangay", "").strip(),
        municipality_city=data.get("municipality_city", "").strip(),
        province=data.get("province", "").strip(),
        postal_code=data.get("postal_code", "").strip(),
        country=data.get("country", "Philippines").strip() or "Philippines",
        gps_coordinates=(data.get("gps_coordinates") or "").strip(),
        address_type=address_type,
    )


def create_registration_documents(user, documents, vehicle=None):
    created_documents = []
    for document in documents:
        document_type = str(document["type"]).strip()
        file_url = str(document["url"]).strip()
        path = urlsplit(file_url).path
        file_extension = path.rsplit(".", 1)[-1].lower() if "." in path else ""
        created_documents.append(
            ElectronicDocument.objects.create(
                user=user,
                vehicle=vehicle(document_type) if callable(vehicle) else vehicle,
                doc_title=document_type,
                doc_type=resolve_enum_order_id("document_type", document_type),
                file_url=file_url,
                file_extension=file_extension,
                verification_status=0,
            )
        )
    return created_documents
