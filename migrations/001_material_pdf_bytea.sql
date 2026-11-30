-- Neon PostgreSQL migration: persist uploaded PDF bytes in material.file_data.
-- Existing material rows must be re-uploaded; approved migration behavior.
-- Back up and review the target database before running this destructive step.
BEGIN;

DELETE FROM material;

ALTER TABLE material
    DROP COLUMN file_pth,
    ADD COLUMN file_data BYTEA NOT NULL;

ALTER TABLE material
    ADD CONSTRAINT material_file_data_size_ck
    CHECK (octet_length(file_data) = file_sz);

COMMIT;
