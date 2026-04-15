CREATE TABLE IF NOT EXISTS relational_facts (
    id BIGSERIAL PRIMARY KEY,
    fact_id VARCHAR(255) UNIQUE NOT NULL,
    tenant_id VARCHAR(255) NOT NULL,
    workspace_id VARCHAR(255) NOT NULL,
    
    entity_id VARCHAR(255) NOT NULL,
    attribute VARCHAR(255) NOT NULL,
    value JSONB,
    version INTEGER DEFAULT 1,
    is_active BOOLEAN DEFAULT TRUE,
    invalidated_at TIMESTAMP WITH TIME ZONE,
    conflict_reason TEXT,
    
    namespace VARCHAR(500),
    source TEXT,
    source_refs TEXT[],
    confidence FLOAT DEFAULT 1.0,
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    
    CONSTRAINT valid_confidence CHECK (confidence >= 0 AND confidence <= 1)
);

CREATE TABLE IF NOT EXISTS fact_history (
    id BIGSERIAL PRIMARY KEY,
    fact_id VARCHAR(255) NOT NULL,
    entity_id VARCHAR(255) NOT NULL,
    attribute VARCHAR(255) NOT NULL,
    value JSONB,
    version INTEGER NOT NULL,
    is_active BOOLEAN,
    invalidated_at TIMESTAMP WITH TIME ZONE,
    invalidated_reason TEXT,
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    
    FOREIGN KEY (fact_id) REFERENCES relational_facts(fact_id) ON DELETE CASCADE
);

CREATE INDEX idx_relational_facts_fact_id ON relational_facts(fact_id);
CREATE INDEX idx_relational_facts_entity_attribute ON relational_facts(entity_id, attribute);
CREATE INDEX idx_relational_facts_active ON relational_facts(is_active) WHERE is_active = TRUE;
CREATE INDEX idx_relational_facts_workspace ON relational_facts(tenant_id, workspace_id);
CREATE INDEX idx_relational_facts_namespace ON relational_facts(namespace);

CREATE INDEX idx_fact_history_fact_id ON fact_history(fact_id);
CREATE INDEX idx_fact_history_entity ON fact_history(entity_id, attribute);
CREATE INDEX idx_fact_history_version ON fact_history(version);

COMMENT ON TABLE relational_facts IS 'Canonical facts for long-term relational memory';
COMMENT ON COLUMN relational_facts.entity_id IS 'Entity identifier (e.g., user ID, project name)';
COMMENT ON COLUMN relational_facts.attribute IS 'Attribute name (e.g., preference, status, constraint)';
COMMENT ON COLUMN relational_facts.is_active IS 'Whether this fact is currently valid';
COMMENT ON TABLE fact_history IS 'Historical versions of facts for audit trail';
