-- REVIEW BEFORE RUNNING IN PGADMIN.
--
-- Removes only the 30 accounts created by demo_dashboard_records.sql and
-- their original farms, buyers, companies, vehicles, placeholder addresses,
-- and seed-created audit rows. It never uses CASCADE or resets sequences.
-- It refuses to delete anything if the original set is incomplete, a marker
-- was changed, or other records refer to any of these rows. Extra audit
-- activity for these records also blocks removal; it is not silently erased.
--
-- Back up the selected database and review this file before executing it.
-- Run the WHOLE file on the intended database. It takes brief write-blocking
-- locks on the affected and referencing tables and gives up after five
-- seconds if a lock cannot be obtained. If it reports an error, all changes
-- roll back; review the reported dependency rather than bypassing the check.
-- Confirm that the final command reports COMMIT.

BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

CREATE TEMP TABLE demo_cleanup_targets (
    table_name text NOT NULL,
    id bigint NOT NULL,
    PRIMARY KEY (table_name, id)
) ON COMMIT DROP;

CREATE TEMP TABLE demo_cleanup_tables (
    table_name text PRIMARY KEY,
    pk_column text NOT NULL
) ON COMMIT DROP;

INSERT INTO demo_cleanup_tables VALUES
    ('USERS', 'user_id'),
    ('ADDRESSES', 'address_id'),
    ('FARMS', 'farm_id'),
    ('BULK_BUYERS', 'business_id'),
    ('LOGISTICS_COMPANIES', 'logistics_business_id'),
    ('VEHICLES', 'vehicle_id'),
    ('AUDIT_LOGS', 'log_id');

-- Application relationships are checked even if a legacy database lacks a
-- physical foreign-key constraint. Additional database FKs are checked too.
CREATE TEMP TABLE demo_cleanup_relationships (
    child_schema text NOT NULL,
    child_table text NOT NULL,
    child_column text NOT NULL,
    parent_table text NOT NULL,
    parent_column text NOT NULL,
    PRIMARY KEY (child_schema, child_table, child_column, parent_table, parent_column)
) ON COMMIT DROP;

INSERT INTO demo_cleanup_relationships
SELECT current_schema(), child_table, child_column, parent_table, parent_column
FROM (VALUES
    ('USERS', 'personal_address_id', 'ADDRESSES', 'address_id'),
    ('ACCOUNT_CODE_REQUESTS', 'user_id', 'USERS', 'user_id'),
    ('FARMER_MESSAGES', 'recipient_id', 'USERS', 'user_id'),
    ('FARMER_MESSAGES', 'sender_id', 'USERS', 'user_id'),
    ('PHONE_NUMBERS', 'user_id', 'USERS', 'user_id'),
    ('EMAIL_ADDRESSES', 'user_id', 'USERS', 'user_id'),
    ('ELECTRONIC_DOCUMENTS', 'user_id', 'USERS', 'user_id'),
    ('ELECTRONIC_DOCUMENTS', 'vehicle_id', 'VEHICLES', 'vehicle_id'),
    ('AUDIT_LOGS', 'user_id', 'USERS', 'user_id'),
    ('ORDERS', 'buyer_id', 'USERS', 'user_id'),
    ('FARMS', 'user_id', 'USERS', 'user_id'),
    ('FARMS', 'address_id', 'ADDRESSES', 'address_id'),
    ('CROPS', 'farm_id', 'FARMS', 'farm_id'),
    ('CROP_CALENDARS', 'pickup_address_id', 'ADDRESSES', 'address_id'),
    ('FARMER_CODE_REQUESTS', 'user_id', 'USERS', 'user_id'),
    ('FARMER_DOCUMENT_REQUESTS', 'user_id', 'USERS', 'user_id'),
    ('FARMER_REVOKED_REFRESH_TOKENS', 'user_id', 'USERS', 'user_id'),
    ('FARMER_ADMIN_AUDIT_EVENTS', 'user_id', 'USERS', 'user_id'),
    ('BULK_BUYERS', 'user_id', 'USERS', 'user_id'),
    ('BULK_BUYERS', 'address_id', 'ADDRESSES', 'address_id'),
    ('businesses_orderreservation', 'pickup_address_id', 'ADDRESSES', 'address_id'),
    ('businesses_orderreservation', 'destination_address_id', 'ADDRESSES', 'address_id'),
    ('LOGISTICS_COMPANIES', 'user_id', 'USERS', 'user_id'),
    ('LOGISTICS_COMPANIES', 'address_id', 'ADDRESSES', 'address_id'),
    ('VEHICLES', 'user_id', 'USERS', 'user_id'),
    ('VEHICLES', 'logistics_business_id', 'LOGISTICS_COMPANIES', 'logistics_business_id'),
    ('DELIVERY_TRIPS', 'driver_id', 'USERS', 'user_id'),
    ('DELIVERY_TRIPS', 'vehicle_id', 'VEHICLES', 'vehicle_id'),
    ('logistics_deliveryassignment', 'company_id', 'LOGISTICS_COMPANIES', 'logistics_business_id'),
    ('VEHICLE_STATUS_HISTORY', 'vehicle_id', 'VEHICLES', 'vehicle_id')
) AS links(child_table, child_column, parent_table, parent_column);

DO $cleanup$
DECLARE
    item record;
    child_pk text;
    has_dependency boolean;
    number_found bigint;
BEGIN
    IF EXISTS (
        SELECT 1
        FROM pg_constraint c
        JOIN pg_class parent ON parent.oid = c.confrelid
        JOIN pg_namespace pn ON pn.oid = parent.relnamespace
        JOIN demo_cleanup_tables t ON t.table_name = parent.relname
        WHERE c.contype = 'f' AND pn.nspname = current_schema()
          AND cardinality(c.conkey) <> 1
    ) THEN
        RAISE EXCEPTION 'A composite foreign key references a demo target table; review it manually';
    END IF;

    INSERT INTO demo_cleanup_relationships
    SELECT child_ns.nspname, child.relname, child_attr.attname,
           parent.relname, parent_attr.attname
    FROM pg_constraint c
    JOIN pg_class parent ON parent.oid = c.confrelid
    JOIN pg_namespace parent_ns ON parent_ns.oid = parent.relnamespace
    JOIN demo_cleanup_tables t ON t.table_name = parent.relname
    JOIN pg_class child ON child.oid = c.conrelid
    JOIN pg_namespace child_ns ON child_ns.oid = child.relnamespace
    JOIN pg_attribute child_attr
      ON child_attr.attrelid = child.oid AND child_attr.attnum = c.conkey[1]
    JOIN pg_attribute parent_attr
      ON parent_attr.attrelid = parent.oid AND parent_attr.attnum = c.confkey[1]
    WHERE c.contype = 'f' AND parent_ns.nspname = current_schema()
      AND cardinality(c.conkey) = 1
    ON CONFLICT DO NOTHING;

    IF EXISTS (
        SELECT 1 FROM demo_cleanup_relationships r
        JOIN demo_cleanup_tables t ON t.table_name = r.parent_table
        WHERE r.parent_column <> t.pk_column
    ) THEN
        RAISE EXCEPTION 'A relationship references a non-primary-key column; review it manually';
    END IF;

    -- Lock in a consistent order before inspecting or removing related data.
    FOR item IN
        SELECT schema_name, table_name FROM (
            SELECT current_schema() AS schema_name, table_name FROM demo_cleanup_tables
            UNION
            SELECT child_schema, child_table FROM demo_cleanup_relationships
        ) AS tables_to_lock ORDER BY schema_name, table_name
    LOOP
        EXECUTE format('LOCK TABLE %I.%I IN SHARE ROW EXCLUSIVE MODE',
                       item.schema_name, item.table_name);
    END LOOP;

    IF EXISTS (
        SELECT 1
        FROM pg_constraint c
        JOIN pg_class parent ON parent.oid = c.confrelid
        JOIN pg_namespace parent_ns ON parent_ns.oid = parent.relnamespace
        JOIN demo_cleanup_tables t ON t.table_name = parent.relname
        JOIN pg_class child ON child.oid = c.conrelid
        JOIN pg_namespace child_ns ON child_ns.oid = child.relnamespace
        JOIN pg_attribute child_attr
          ON child_attr.attrelid = child.oid AND child_attr.attnum = c.conkey[1]
        JOIN pg_attribute parent_attr
          ON parent_attr.attrelid = parent.oid AND parent_attr.attnum = c.confkey[1]
        WHERE c.contype = 'f' AND parent_ns.nspname = current_schema()
          AND (cardinality(c.conkey) <> 1 OR NOT EXISTS (
              SELECT 1 FROM demo_cleanup_relationships r
              WHERE r.child_schema = child_ns.nspname AND r.child_table = child.relname
                AND r.child_column = child_attr.attname AND r.parent_table = parent.relname
                AND r.parent_column = parent_attr.attname
          ))
    ) THEN
        RAISE EXCEPTION 'A relationship changed while acquiring locks; retry after review';
    END IF;

    INSERT INTO demo_cleanup_targets
    SELECT 'USERS', u."user_id"
    FROM (SELECT kind, n,
                 'fth_demo_20261118_' || kind || '_' || lpad(n::text, 2, '0') AS username
          FROM unnest(ARRAY['farmer', 'buyer', 'logistics']) kind
          CROSS JOIN generate_series(1, 10) n) expected
    JOIN "USERS" u ON u."username" = expected.username
    WHERE u."password_hash" = '!'
      AND u."first_name" = 'TEST ' || upper(expected.kind)
      AND u."last_name" = 'TEST RECORD ' || lpad(expected.n::text, 2, '0');
    IF (SELECT count(*) FROM demo_cleanup_targets WHERE table_name = 'USERS') <> 30 THEN
        RAISE EXCEPTION 'Expected 30 unchanged demo account markers; inspect accounts before cleanup';
    END IF;

    INSERT INTO demo_cleanup_targets
    SELECT 'FARMS', f."farm_id"
    FROM "FARMS" f
    JOIN "USERS" u ON u."user_id" = f."user_id"
    JOIN demo_cleanup_targets t ON t.table_name = 'USERS' AND t.id = u."user_id"
    JOIN "ADDRESSES" a ON a."address_id" = f."address_id"
    WHERE u."username" LIKE 'fth_demo_20261118_farmer_%'
      AND f."farm_size_hectares" = right(u."username", 2)::integer * 0.75
      AND a."street_address" = 'TEST ONLY - NOT A REAL STREET'
      AND a."address_type" = 'farm';

    INSERT INTO demo_cleanup_targets
    SELECT 'BULK_BUYERS', b."business_id"
    FROM "BULK_BUYERS" b
    JOIN "USERS" u ON u."user_id" = b."user_id"
    JOIN demo_cleanup_targets t ON t.table_name = 'USERS' AND t.id = u."user_id"
    JOIN "ADDRESSES" a ON a."address_id" = b."address_id"
    WHERE u."username" LIKE 'fth_demo_20261118_buyer_%'
      AND b."business_name" = 'TEST BULK BUYER ' || right(u."username", 2)
      AND a."street_address" = 'TEST ONLY - NOT A REAL STREET'
      AND a."address_type" = 'business';

    INSERT INTO demo_cleanup_targets
    SELECT 'LOGISTICS_COMPANIES', c."logistics_business_id"
    FROM "LOGISTICS_COMPANIES" c
    JOIN "USERS" u ON u."user_id" = c."user_id"
    JOIN demo_cleanup_targets t ON t.table_name = 'USERS' AND t.id = u."user_id"
    JOIN "ADDRESSES" a ON a."address_id" = c."address_id"
    WHERE u."username" LIKE 'fth_demo_20261118_logistics_%'
      AND c."business_name" = 'TEST LOGISTICS COMPANY ' || right(u."username", 2)
      AND c."contact_phone" = 'TEST ONLY - NO PHONE'
      AND c."contact_email" = 'fth-demo-logistics-' || right(u."username", 2) || '@example.invalid'
      AND a."street_address" = 'TEST ONLY - NOT A REAL STREET'
      AND a."address_type" = 'logistics_business';

    INSERT INTO demo_cleanup_targets
    SELECT 'VEHICLES', v."vehicle_id"
    FROM "VEHICLES" v
    JOIN "USERS" u ON u."user_id" = v."user_id"
    JOIN demo_cleanup_targets t ON t.table_name = 'USERS' AND t.id = u."user_id"
    JOIN demo_cleanup_targets company ON company.table_name = 'LOGISTICS_COMPANIES'
                                     AND company.id = v."logistics_business_id"
    JOIN "LOGISTICS_COMPANIES" c ON c."logistics_business_id" = company.id
                               AND c."user_id" = u."user_id"
    WHERE u."username" LIKE 'fth_demo_20261118_logistics_%'
      AND v."plate_number" = 'FTH-DEMO-20261118-' || right(u."username", 2)
      AND v."truck_model" = 'TEST VEHICLE';

    FOR item IN SELECT unnest(ARRAY['FARMS', 'BULK_BUYERS',
                                  'LOGISTICS_COMPANIES', 'VEHICLES']) AS table_name LOOP
        SELECT count(*) INTO number_found FROM demo_cleanup_targets
        WHERE table_name = item.table_name;
        IF number_found <> 10 THEN
            RAISE EXCEPTION 'Expected 10 original % records, found %; inspect before cleanup',
                            item.table_name, number_found;
        END IF;
    END LOOP;

    IF EXISTS (
        SELECT 1 FROM "USERS" u
        JOIN demo_cleanup_targets t ON t.table_name = 'USERS' AND t.id = u."user_id"
        WHERE (u."username" LIKE 'fth_demo_20261118_farmer_%' AND
               (SELECT count(*) FROM "FARMS" f JOIN demo_cleanup_targets x
                ON x.table_name = 'FARMS' AND x.id = f."farm_id"
                WHERE f."user_id" = u."user_id") <> 1)
           OR (u."username" LIKE 'fth_demo_20261118_buyer_%' AND
               (SELECT count(*) FROM "BULK_BUYERS" b JOIN demo_cleanup_targets x
                ON x.table_name = 'BULK_BUYERS' AND x.id = b."business_id"
                WHERE b."user_id" = u."user_id") <> 1)
           OR (u."username" LIKE 'fth_demo_20261118_logistics_%' AND
               ((SELECT count(*) FROM "LOGISTICS_COMPANIES" c JOIN demo_cleanup_targets x
                 ON x.table_name = 'LOGISTICS_COMPANIES' AND x.id = c."logistics_business_id"
                 WHERE c."user_id" = u."user_id") <> 1
                OR (SELECT count(*) FROM "VEHICLES" v JOIN demo_cleanup_targets x
                    ON x.table_name = 'VEHICLES' AND x.id = v."vehicle_id"
                    WHERE v."user_id" = u."user_id") <> 1))
    ) THEN
        RAISE EXCEPTION 'Demo account relationships no longer match the original seed';
    END IF;

    INSERT INTO demo_cleanup_targets
    SELECT 'ADDRESSES', a."address_id"
    FROM "ADDRESSES" a
    WHERE a."street_address" = 'TEST ONLY - NOT A REAL STREET'
      AND a."address_id" IN (
          SELECT u."personal_address_id" FROM "USERS" u
          JOIN demo_cleanup_targets t ON t.table_name = 'USERS' AND t.id = u."user_id"
          UNION
          SELECT f."address_id" FROM "FARMS" f
          JOIN demo_cleanup_targets t ON t.table_name = 'FARMS' AND t.id = f."farm_id"
          UNION
          SELECT b."address_id" FROM "BULK_BUYERS" b
          JOIN demo_cleanup_targets t ON t.table_name = 'BULK_BUYERS' AND t.id = b."business_id"
          UNION
          SELECT c."address_id" FROM "LOGISTICS_COMPANIES" c
          JOIN demo_cleanup_targets t ON t.table_name = 'LOGISTICS_COMPANIES'
                                     AND t.id = c."logistics_business_id"
      );
    IF (SELECT count(*) FROM demo_cleanup_targets WHERE table_name = 'ADDRESSES') <> 60 THEN
        RAISE EXCEPTION 'Expected 60 distinct original placeholder addresses; inspect before cleanup';
    END IF;

    INSERT INTO demo_cleanup_targets
    SELECT 'AUDIT_LOGS', a."log_id"
    FROM "AUDIT_LOGS" a
    JOIN "USERS" u ON u."user_id" = a."user_id"
    JOIN demo_cleanup_targets account ON account.table_name = 'USERS' AND account.id = u."user_id"
    JOIN demo_cleanup_targets target ON target.table_name = a."target_table"
                                    AND target.id = a."target_id"
    WHERE a."action_type" = 'CREATE'
      AND a."new_values" = json_build_object(
          'source', 'dummy dashboard seed', 'username', u."username"
      )::text
      AND ((a."target_table" = 'USERS' AND a."target_id" = u."user_id"
            AND u."username" LIKE 'fth_demo_20261118_farmer_%')
           OR (a."target_table" = 'BULK_BUYERS' AND EXISTS (
               SELECT 1 FROM "BULK_BUYERS" b
               WHERE b."business_id" = a."target_id" AND b."user_id" = u."user_id"))
           OR (a."target_table" = 'VEHICLES' AND EXISTS (
               SELECT 1 FROM "VEHICLES" v
               WHERE v."vehicle_id" = a."target_id" AND v."user_id" = u."user_id")));
    IF (SELECT count(*) FROM demo_cleanup_targets WHERE table_name = 'AUDIT_LOGS') <> 30 THEN
        RAISE EXCEPTION 'Expected 30 original seed audit rows; inspect before cleanup';
    END IF;
    IF EXISTS (
        SELECT 1 FROM "USERS" u
        JOIN demo_cleanup_targets account ON account.table_name = 'USERS' AND account.id = u."user_id"
        WHERE (SELECT count(*) FROM "AUDIT_LOGS" a JOIN demo_cleanup_targets t
               ON t.table_name = 'AUDIT_LOGS' AND t.id = a."log_id"
               WHERE a."user_id" = u."user_id") <> 1
    ) THEN
        RAISE EXCEPTION 'Demo audit records no longer match the original seed';
    END IF;

    FOR item IN SELECT * FROM demo_cleanup_relationships
                ORDER BY child_schema, child_table, child_column LOOP
        SELECT pk_column INTO child_pk FROM demo_cleanup_tables
        WHERE table_name = item.child_table AND item.child_schema = current_schema();
        EXECUTE format(
            'SELECT EXISTS (SELECT 1 FROM %I.%I child
             JOIN demo_cleanup_targets parent ON parent.table_name = $1 AND parent.id = child.%I
             %s)',
            item.child_schema, item.child_table, item.child_column,
            CASE WHEN child_pk IS NULL THEN ''
                 ELSE format('WHERE NOT EXISTS (
                     SELECT 1 FROM demo_cleanup_targets owned
                     WHERE owned.table_name = %L AND owned.id = child.%I)',
                     item.child_table, child_pk) END
        ) INTO has_dependency USING item.parent_table;
        IF has_dependency THEN
            RAISE EXCEPTION 'Additional data in %.%.% references demo % records; inspect before cleanup',
                item.child_schema, item.child_table, item.child_column, item.parent_table;
        END IF;
    END LOOP;

    IF EXISTS (
        SELECT 1 FROM "AUDIT_LOGS" a
        JOIN demo_cleanup_targets t ON t.id = a."target_id"
            AND (t.table_name = a."target_table"
                 OR (t.table_name = 'BULK_BUYERS' AND a."target_table" = 'BUSINESSES')
                 OR (t.table_name = 'LOGISTICS_COMPANIES' AND a."target_table" = 'LOGISTICS_BUSINESSES'))
        WHERE NOT EXISTS (
            SELECT 1 FROM demo_cleanup_targets owned
            WHERE owned.table_name = 'AUDIT_LOGS' AND owned.id = a."log_id"
        )
    ) THEN
        RAISE EXCEPTION 'Additional audit activity references demo records; inspect before cleanup';
    END IF;

    DELETE FROM "AUDIT_LOGS" WHERE "log_id" IN
        (SELECT id FROM demo_cleanup_targets WHERE table_name = 'AUDIT_LOGS');
    DELETE FROM "VEHICLES" WHERE "vehicle_id" IN
        (SELECT id FROM demo_cleanup_targets WHERE table_name = 'VEHICLES');
    DELETE FROM "FARMS" WHERE "farm_id" IN
        (SELECT id FROM demo_cleanup_targets WHERE table_name = 'FARMS');
    DELETE FROM "BULK_BUYERS" WHERE "business_id" IN
        (SELECT id FROM demo_cleanup_targets WHERE table_name = 'BULK_BUYERS');
    DELETE FROM "LOGISTICS_COMPANIES" WHERE "logistics_business_id" IN
        (SELECT id FROM demo_cleanup_targets WHERE table_name = 'LOGISTICS_COMPANIES');
    DELETE FROM "USERS" WHERE "user_id" IN
        (SELECT id FROM demo_cleanup_targets WHERE table_name = 'USERS');
    DELETE FROM "ADDRESSES" WHERE "address_id" IN
        (SELECT id FROM demo_cleanup_targets WHERE table_name = 'ADDRESSES');

    RAISE NOTICE 'Removed the 30 demo accounts and their original associated records.';
END
$cleanup$;

COMMIT;
