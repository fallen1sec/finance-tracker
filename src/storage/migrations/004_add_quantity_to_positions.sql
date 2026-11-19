-- Add nullable quantity_dec TEXT column (canonical Decimal via format(d, 'f'))
-- Stored as canonical Decimal via format(d, 'f'). Never SUM or ORDER BY in SQL.
ALTER TABLE portfolio_positions ADD COLUMN quantity_dec TEXT
    CHECK (quantity_dec IS NULL OR quantity_dec NOT GLOB '*[eE]*');