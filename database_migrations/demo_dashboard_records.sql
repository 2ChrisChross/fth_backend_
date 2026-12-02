-- REVIEW BEFORE RUNNING IN PGADMIN.
--
-- Creates 10 farmers (each with one farm), 10 bulk buyers, and 10 logistics
-- companies (each with one vehicle). Each group has five pending and five
-- verified records. Logistics vehicles have matching pending/healthy statuses.
-- All names, usernames, addresses, companies, and vehicle plates are marked
-- as TEST. The addresses use valid Region III locality names, but their street
-- lines are placeholders, not actual locations. No GPS coordinates are added.
--
-- These are real rows in the selected database and affect live dashboard
-- counts and filters. Verified companies may appear to real application users.
-- Passwords are unusable, and there are no real contact details, verification
-- requests, documents, crop records, listings, orders, or deliveries. Pending
-- entries are dashboard samples, not complete registration workflows.
--
-- First verify the database selected in pgAdmin and back it up. Apply Django
-- migration api.0013_region3_localities before running this file. This script
-- makes no changes to existing rows. It aborts on a reserved username or plate
-- collision, missing/ambiguous role or body-type values, or missing locality
-- data. Re-running it therefore aborts instead of making duplicate records.
-- A transaction rolls back all inserts on error. PostgreSQL sequences may still
-- advance on rollback. Do not remove these rows blindly after they have been
-- used or linked to other records; review their relationships first.

BEGIN;

-- Serialize the collision check with other user and vehicle insertions.
LOCK TABLE "USERS", "VEHICLES" IN SHARE ROW EXCLUSIVE MODE;

DO $seed$
DECLARE
    prefix constant text := 'fth_demo_20261118_';
    provinces constant text[] := ARRAY[
        'Aurora', 'Bataan', 'Bulacan', 'Nueva Ecija',
        'Pampanga', 'Tarlac', 'Zambales'
    ];
    enum_column text;
    farmer_role bigint;
    buyer_role bigint;
    logistics_role bigint;
    other_body_type bigint;
    kind text;
    i integer;
    province_name text;
    city_name text;
    barangay_name text;
    personal_address_id integer;
    organization_address_id integer;
    new_user_id integer;
    new_company_id integer;
    new_entity_id integer;
    new_username text;
    new_plate text;
    verified smallint;
    audit_table text;
BEGIN
    IF EXISTS (
        SELECT 1 FROM "USERS"
        WHERE left(lower("username"), length(prefix)) = prefix
    ) OR EXISTS (
        SELECT 1 FROM "VEHICLES"
        WHERE left(upper("plate_number"), length('FTH-DEMO-20261118-'))
            = 'FTH-DEMO-20261118-'
    ) THEN
        RAISE EXCEPTION 'Demo username or plate prefix already exists; no rows inserted';
    END IF;

    -- Match resolve_enum_order_id: prefer the legacy order_id if present.
    SELECT CASE
        WHEN EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = current_schema()
              AND table_name = 'ENUMERATED_VALUES' AND column_name = 'order_id'
        ) THEN 'order_id'
        WHEN EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = current_schema()
              AND table_name = 'ENUMERATED_VALUES' AND column_name = 'ordering'
        ) THEN 'ordering'
        ELSE NULL
    END INTO enum_column;
    IF enum_column IS NULL THEN
        RAISE EXCEPTION 'No supported enumerated-value ordering column exists';
    END IF;

    EXECUTE format(
        'SELECT %I FROM "ENUMERATED_VALUES" WHERE lower("type") = $1 AND lower("value") = $2',
        enum_column
    ) INTO STRICT farmer_role USING 'role', 'farmer';
    EXECUTE format(
        'SELECT %I FROM "ENUMERATED_VALUES" WHERE lower("type") = $1 AND lower("value") = $2',
        enum_column
    ) INTO STRICT buyer_role USING 'role', 'bulk_buyer';
    EXECUTE format(
        'SELECT %I FROM "ENUMERATED_VALUES" WHERE lower("type") = $1 AND lower("value") = $2',
        enum_column
    ) INTO STRICT logistics_role USING 'role', 'logistics_manager';
    EXECUTE format(
        'SELECT %I FROM "ENUMERATED_VALUES" WHERE lower("type") = $1 AND lower("value") = $2',
        enum_column
    ) INTO STRICT other_body_type USING 'body_type', 'other';
    IF farmer_role IS NULL OR buyer_role IS NULL OR logistics_role IS NULL
       OR other_body_type IS NULL THEN
        RAISE EXCEPTION 'A required enum has a NULL ordering value';
    END IF;
    IF farmer_role = buyer_role OR farmer_role = logistics_role
       OR buyer_role = logistics_role THEN
        RAISE EXCEPTION 'Farmer, buyer, and logistics roles must be distinct';
    END IF;

    FOREACH kind IN ARRAY ARRAY['farmer', 'buyer', 'logistics'] LOOP
        FOR i IN 1..10 LOOP
            province_name := provinces[((i - 1) % 7) + 1];
            SELECT m."name", b."name" INTO city_name, barangay_name
            FROM "MUNICIPALITIES" AS m
            JOIN "PROVINCES" AS p ON p."code" = m."province_id"
            JOIN LATERAL (
                SELECT "name" FROM "BARANGAYS"
                WHERE "municipality_id" = m."code"
                ORDER BY "name", "code" LIMIT 1
            ) AS b ON true
            WHERE p."name" = province_name
            ORDER BY m."name", m."code"
            OFFSET ((i - 1) / 7) LIMIT 1;
            IF city_name IS NULL OR barangay_name IS NULL THEN
                RAISE EXCEPTION 'Missing locality for demo province %', province_name;
            END IF;

            verified := CASE WHEN i <= 5 THEN 0 ELSE 1 END;
            new_username := prefix || kind || '_' || lpad(i::text, 2, '0');
            INSERT INTO "ADDRESSES" (
                "street_address", "barangay", "municipality_city", "province",
                "country", "address_type"
            ) VALUES (
                'TEST ONLY - NOT A REAL STREET', barangay_name, city_name,
                province_name, 'Philippines', 'residence'
            ) RETURNING "address_id" INTO personal_address_id;

            INSERT INTO "ADDRESSES" (
                "street_address", "barangay", "municipality_city", "province",
                "country", "address_type"
            ) VALUES (
                'TEST ONLY - NOT A REAL STREET', barangay_name, city_name,
                province_name, 'Philippines',
                CASE kind WHEN 'farmer' THEN 'farm'
                          WHEN 'buyer' THEN 'business'
                          ELSE 'logistics_business' END
            ) RETURNING "address_id" INTO organization_address_id;

            INSERT INTO "USERS" (
                "username", "password_hash", "personal_address_id", "role",
                "is_verified", "first_name", "last_name"
            ) VALUES (
                new_username, '!', personal_address_id,
                CASE kind WHEN 'farmer' THEN farmer_role
                          WHEN 'buyer' THEN buyer_role ELSE logistics_role END,
                verified, 'TEST ' || upper(kind), 'TEST RECORD ' || lpad(i::text, 2, '0')
            ) RETURNING "user_id" INTO new_user_id;

            IF kind = 'farmer' THEN
                INSERT INTO "FARMS" ("user_id", "address_id", "farm_size_hectares")
                VALUES (new_user_id, organization_address_id, i * 0.75)
                RETURNING "farm_id" INTO new_entity_id;
                audit_table := 'USERS';
                new_entity_id := new_user_id;
            ELSIF kind = 'buyer' THEN
                INSERT INTO "BULK_BUYERS" (
                    "user_id", "address_id", "business_name", "is_verified",
                    "date_time_created"
                ) VALUES (
                    new_user_id, organization_address_id,
                    'TEST BULK BUYER ' || lpad(i::text, 2, '0'), verified, now()
                ) RETURNING "business_id" INTO new_entity_id;
                audit_table := 'BULK_BUYERS';
            ELSE
                INSERT INTO "LOGISTICS_COMPANIES" (
                    "user_id", "address_id", "business_name", "contact_phone",
                    "contact_email", "is_verified", "date_time_created"
                ) VALUES (
                    new_user_id, organization_address_id,
                    'TEST LOGISTICS COMPANY ' || lpad(i::text, 2, '0'),
                    'TEST ONLY - NO PHONE',
                    'fth-demo-logistics-' || lpad(i::text, 2, '0') || '@example.invalid',
                    verified, now()
                ) RETURNING "logistics_business_id" INTO new_company_id;
                new_plate := 'FTH-DEMO-20261118-' || lpad(i::text, 2, '0');
                INSERT INTO "VEHICLES" (
                    "user_id", "logistics_business_id", "truck_model", "plate_number",
                    "max_weight_capacity_kg", "max_volume_capacity_m3", "body_type",
                    "is_refrigerated", "current_health_status"
                ) VALUES (
                    new_user_id, new_company_id, 'TEST VEHICLE', new_plate,
                    1000 + i * 250, 5 + i, other_body_type, i % 2, verified
                ) RETURNING "vehicle_id" INTO new_entity_id;
                audit_table := 'VEHICLES';
            END IF;

            INSERT INTO "AUDIT_LOGS" (
                "user_id", "action_type", "target_table", "target_id",
                "new_values", "created_at"
            ) VALUES (
                new_user_id, 'CREATE', audit_table, new_entity_id,
                json_build_object('source', 'dummy dashboard seed', 'username', new_username)::text,
                now()
            );
        END LOOP;
    END LOOP;
    RAISE NOTICE 'Created 10 test farmers, 10 test buyers, and 10 test logistics companies.';
END
$seed$;

-- Verification counts are shown before COMMIT. Confirm that COMMIT succeeds.
SELECT
    split_part("username", '_', 4) AS demo_group,
    "is_verified",
    count(*) AS records
FROM "USERS"
WHERE left("username", length('fth_demo_20261118_')) = 'fth_demo_20261118_'
GROUP BY 1, 2
ORDER BY 1, 2;

COMMIT;
