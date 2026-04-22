-- Migration 005: Add entity classification columns to relational_facts table
-- Adds entity_type and domain columns for automatic fact classification
-- based on domain dictionary lookup during INSERT.
-- Note: The actual table name is 'relational_facts' (not 'facts').

-- Add entity_type column: classifies the subject entity (PRODUCT, TECHNOLOGY, etc.)
ALTER TABLE relational_facts ADD COLUMN IF NOT EXISTS entity_type VARCHAR(100);

-- Add domain column: classifies the fact domain (industrial, general, etc.)
ALTER TABLE relational_facts ADD COLUMN IF NOT EXISTS domain VARCHAR(100);

-- Partial indexes for efficient filtering (only index non-NULL values)
CREATE INDEX IF NOT EXISTS idx_facts_entity_type ON relational_facts(entity_type) WHERE entity_type IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_facts_domain ON relational_facts(domain) WHERE domain IS NOT NULL;

COMMENT ON COLUMN relational_facts.entity_type IS 'Auto-classified entity type from domain dictionary (e.g. PRODUCT, TECHNOLOGY, EQUIPMENT_SPEC)';
COMMENT ON COLUMN relational_facts.domain IS 'Fact domain classification (industrial for dictionary-matched entities, general otherwise)';
