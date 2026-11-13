"""Database-enforced catalog rules (PRD Data model, rules 1–6). See docs/data-model.md.

Every refusal is a PostgreSQL check violation (SQLSTATE 23514) carrying a stable rule name in
CONSTRAINT and a plain message, so the import (S03) and the forms (S11) can explain it.
"""

from django.db import migrations

RAISE = "USING ERRCODE = 'check_violation', CONSTRAINT = '{rule}'"

FORWARD = f"""
-- Permanent link numbers (L0001 ...). Never reused; S03 moves it past the imported numbers.
CREATE SEQUENCE IF NOT EXISTS catalog_link_number_seq START 1;
-- @@

CREATE OR REPLACE FUNCTION catalog_link_code(n bigint) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
    SELECT 'L' || CASE WHEN n < 10000 THEN lpad(n::text, 4, '0') ELSE n::text END
$$;
-- @@

-- Rules 1-3 and fixed link identity -----------------------------------------------------
CREATE OR REPLACE FUNCTION catalog_link_rules() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    a_panel bigint; b_panel bigint;
    a_media text;  b_media text;
    a_ports int;   b_ports int;
    trunk_media text; trunk_ports int;
    clash text;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.number <> OLD.number THEN
            RAISE EXCEPTION 'A link ID never changes (%).', catalog_link_code(OLD.number)
                {RAISE.format(rule="catalog_link_number_fixed")};
        END IF;
        IF NEW.end_a_id <> OLD.end_a_id OR NEW.end_b_id <> OLD.end_b_id THEN
            RAISE EXCEPTION
                'The ends of link % never change. Decommission it and create a new link.',
                catalog_link_code(OLD.number) {RAISE.format(rule="catalog_link_ends_fixed")};
        END IF;
    END IF;

    IF NEW.end_a_id = NEW.end_b_id THEN
        RAISE EXCEPTION 'A link cannot connect a position to itself.'
            {RAISE.format(rule="catalog_link_distinct_ends")};
    END IF;

    trunk_media := CASE NEW.trunk_type WHEN 'MPO-24' THEN 'fiber' WHEN 'UTP-6' THEN 'copper' END;
    trunk_ports := CASE NEW.trunk_type WHEN 'MPO-24' THEN 12 WHEN 'UTP-6' THEN 6 END;
    IF trunk_media IS NULL THEN
        RAISE EXCEPTION 'Unknown trunk type %.', NEW.trunk_type
            {RAISE.format(rule="catalog_link_trunk_fits")};
    END IF;

    SELECT p.panel_id, pn.media, pn.ports_per_position INTO a_panel, a_media, a_ports
        FROM catalog_trunkposition p JOIN catalog_panel pn ON pn.id = p.panel_id
        WHERE p.endpoint_id = NEW.end_a_id;
    SELECT p.panel_id, pn.media, pn.ports_per_position INTO b_panel, b_media, b_ports
        FROM catalog_trunkposition p JOIN catalog_panel pn ON pn.id = p.panel_id
        WHERE p.endpoint_id = NEW.end_b_id;

    -- Panel checks apply when both ends are trunk positions (phase-2 device ports skip them).
    IF a_panel IS NOT NULL AND b_panel IS NOT NULL THEN
        IF a_panel = b_panel THEN
            RAISE EXCEPTION 'A link cannot join two positions on the same panel.'
                {RAISE.format(rule="catalog_link_same_panel")};
        END IF;
        IF a_media <> b_media OR NEW.media <> a_media THEN
            RAISE EXCEPTION
                'Both ends of a link must have the same media (end A %, end B %, link %).',
                a_media, b_media, NEW.media {RAISE.format(rule="catalog_link_same_media")};
        END IF;
        IF trunk_media <> a_media OR trunk_ports <> a_ports OR trunk_ports <> b_ports THEN
            RAISE EXCEPTION 'Trunk type % does not fit these % panels.', NEW.trunk_type, a_media
                {RAISE.format(rule="catalog_link_trunk_fits")};
        END IF;
    END IF;

    -- Rule 1: a position holds at most one planned or active link. Lock both endpoints first
    -- so two saves at the same moment cannot both pass.
    IF NEW.status IN ('planned', 'active') THEN
        PERFORM 1 FROM catalog_endpoint
            WHERE id IN (NEW.end_a_id, NEW.end_b_id) ORDER BY id FOR UPDATE;
        SELECT catalog_link_code(l.number) INTO clash
            FROM catalog_link l
            WHERE l.id IS DISTINCT FROM NEW.id
              AND l.status IN ('planned', 'active')
              AND (l.end_a_id IN (NEW.end_a_id, NEW.end_b_id)
                   OR l.end_b_id IN (NEW.end_a_id, NEW.end_b_id))
            LIMIT 1;
        IF clash IS NOT NULL THEN
            RAISE EXCEPTION 'This trunk position already has a link (%).', clash
                {RAISE.format(rule="catalog_link_position_free")};
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
-- @@
CREATE TRIGGER catalog_link_rules BEFORE INSERT OR UPDATE ON catalog_link
    FOR EACH ROW EXECUTE FUNCTION catalog_link_rules();
-- @@

-- A panel sits inside its rack ----------------------------------------------------------
CREATE OR REPLACE FUNCTION catalog_panel_rules() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    height int;
BEGIN
    SELECT height_u INTO height FROM catalog_rack WHERE id = NEW.rack_id;
    IF NEW.u_position < 1 OR NEW.u_position > height THEN
        RAISE EXCEPTION 'U% is outside the rack (% U high).', NEW.u_position, height
            {RAISE.format(rule="catalog_panel_u_in_rack")};
    END IF;
    RETURN NEW;
END;
$$;
-- @@
CREATE TRIGGER catalog_panel_rules BEFORE INSERT OR UPDATE ON catalog_panel
    FOR EACH ROW EXECUTE FUNCTION catalog_panel_rules();
-- @@

-- Rule 4: an override stays within the trunk's ports ------------------------------------
CREATE OR REPLACE FUNCTION catalog_override_rules() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    max_port int;
BEGIN
    SELECT CASE trunk_type WHEN 'MPO-24' THEN 12 ELSE 6 END INTO max_port
        FROM catalog_link WHERE id = NEW.link_id;
    IF NEW.a_port < 1 OR NEW.b_port < 1 OR NEW.a_port > max_port OR NEW.b_port > max_port THEN
        RAISE EXCEPTION 'Ports in this trunk are numbered 1 to %.', max_port
            {RAISE.format(rule="catalog_override_port_range")};
    END IF;
    RETURN NEW;
END;
$$;
-- @@
CREATE TRIGGER catalog_override_rules BEFORE INSERT OR UPDATE ON catalog_portoverride
    FOR EACH ROW EXECUTE FUNCTION catalog_override_rules();
-- @@

-- Rule 5: nothing is hard-deleted, history included ---------------------------------------
CREATE OR REPLACE FUNCTION catalog_no_delete() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Catalog records are never deleted (%).', TG_TABLE_NAME
        {RAISE.format(rule="catalog_no_hard_delete")};
END;
$$;
-- @@

DO $$
DECLARE
    t text;
BEGIN
    FOR t IN
        SELECT tablename FROM pg_tables
        WHERE schemaname = current_schema() AND tablename LIKE 'catalog\\_%'
    LOOP
        EXECUTE format(
            'CREATE TRIGGER catalog_no_delete BEFORE DELETE ON %I '
            'FOR EACH ROW EXECUTE FUNCTION catalog_no_delete()', t);
    END LOOP;
    -- Every history row carries a real reason.
    FOR t IN
        SELECT tablename FROM pg_tables
        WHERE schemaname = current_schema() AND tablename LIKE 'catalog\\_historical%'
    LOOP
        EXECUTE format(
            'ALTER TABLE %I ADD CONSTRAINT %I CHECK (btrim(history_change_reason) <> %L)',
            t, t || '_reason_not_empty', '');
    END LOOP;
END;
$$;
"""

REVERSE = """
DO $$
DECLARE
    t text;
BEGIN
    FOR t IN
        SELECT tablename FROM pg_tables
        WHERE schemaname = current_schema() AND tablename LIKE 'catalog\\_%'
    LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS catalog_no_delete ON %I', t);
    END LOOP;
    FOR t IN
        SELECT tablename FROM pg_tables
        WHERE schemaname = current_schema() AND tablename LIKE 'catalog\\_historical%'
    LOOP
        EXECUTE format('ALTER TABLE %I DROP CONSTRAINT IF EXISTS %I', t, t || '_reason_not_empty');
    END LOOP;
END;
$$;
-- @@
DROP TRIGGER IF EXISTS catalog_override_rules ON catalog_portoverride;
DROP TRIGGER IF EXISTS catalog_panel_rules ON catalog_panel;
DROP TRIGGER IF EXISTS catalog_link_rules ON catalog_link;
DROP FUNCTION IF EXISTS catalog_no_delete();
DROP FUNCTION IF EXISTS catalog_override_rules();
DROP FUNCTION IF EXISTS catalog_panel_rules();
DROP FUNCTION IF EXISTS catalog_link_rules();
DROP FUNCTION IF EXISTS catalog_link_code(bigint);
DROP SEQUENCE IF EXISTS catalog_link_number_seq;
"""


def statements(script: str) -> list[str]:
    """One statement per item, so Django does not split the $$ function bodies itself."""
    return [part.strip() for part in script.split("-- @@") if part.strip()]


class Migration(migrations.Migration):
    dependencies = [("catalog", "0001_initial")]

    operations = [migrations.RunSQL(statements(FORWARD), statements(REVERSE))]
