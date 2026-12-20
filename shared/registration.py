from urllib.parse import urlsplit

from django.db import connection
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


def resolve_enum_order_id(enum_type, raw_value):
    if raw_value is None:
        return None

    value = str(raw_value).strip()
    if value == "":
        return None

    if value.isdigit():
        return int(value)

    table_name = connection.ops.quote_name(EnumeratedValue._meta.db_table)
    for column in ("order_id", "ordering"):
        try:
            with atomic(using=connection.alias):
                with connection.cursor() as cursor:
                    cursor.execute(
                        (
                            f"SELECT {column} FROM {table_name} "
                            f"WHERE LOWER(type) = LOWER(%s) "
                            f"AND LOWER(value) = LOWER(%s) LIMIT 1"
                        ),
                        [str(enum_type), value],
                    )
                    row = cursor.fetchone()
                if row:
                    return row[0]
        except Exception:
            continue

    try:
        enum = EnumeratedValue.objects.filter(
            type__iexact=str(enum_type), value__iexact=value
        ).first()
        return enum.ordering if enum is not None else None
    except Exception:
        return None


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
