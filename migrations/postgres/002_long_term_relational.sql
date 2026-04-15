CREATE TABLE IF NOT EXISTS long_term_relational_facts (
    id BIGSERIAL PRIMARY KEY,
    entity_id VARCHAR(255) NOT NULL,
    attribute VARCHAR(255) NOT NULL,
    value TEXT,
    namespace VARCHAR(500) NOT NULL,
    
    content TEXT,
    source VARCHAR(100),
    confidence FLOAT DEFAULT 1.0,
    version INTEGER DEFAULT 1,
    is_active BOOLEAN DEFAULT TRUE,
    invalidated_at TIMESTAMP WITH TIME ZONE,
    conflict_reason TEXT,
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    
    metadata JSONB,
    
    UNIQUE(entity_id, attribute, version)
);

CREATE INDEX idx_relational_entity_attribute ON long_term_relational_facts(entity_id, attribute);
CREATE INDEX idx_relational_namespace ON long_term_relational_facts(namespace);
CREATE INDEX idx_relational_active ON long_term_relational_facts(entity_id, attribute) WHERE is_active = TRUE;
CREATE INDEX idx_relational_version ON long_term_relational_facts(entity_id, attribute, version);

COMMENT ON TABLE long_term_relational_facts IS 'Long-term relational knowledge facts';
COMMENT ON COLUMN long_term_relational_facts.entity_id IS 'Entity identifier (user, project, etc.)';
COMMENT ON COLUMN long_term_relational_facts.attribute IS 'Attribute name (role, deadline, etc.)';
COMMENT ON COLUMN long_term_relational_facts.value IS 'Current attribute value';
COMMENT ON COLUMN long_term_relational_facts.version IS 'Version number for conflict tracking';
COMMENT ON COLUMN long_term_relational_facts.is_active IS 'Whether this fact is currently active';
