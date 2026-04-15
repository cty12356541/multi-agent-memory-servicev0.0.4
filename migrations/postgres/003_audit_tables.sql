CREATE TABLE IF NOT EXISTS audit_logs (
    id BIGSERIAL PRIMARY KEY,
    audit_id VARCHAR(255) UNIQUE NOT NULL,
    tenant_id VARCHAR(255) NOT NULL,
    workspace_id VARCHAR(255) NOT NULL,
    
    agent_name VARCHAR(255) NOT NULL,
    request_id VARCHAR(255),
    session_id VARCHAR(255),
    
    action VARCHAR(100) NOT NULL,
    resource_type VARCHAR(100) NOT NULL,
    resource_id VARCHAR(255),
    
    permission_required VARCHAR(100),
    permission_held BOOLEAN,
    access_granted BOOLEAN,
    
    details JSONB,
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    
    CONSTRAINT valid_action CHECK (action IN (
        'read', 'write', 'delete', 'promote', 'share_access'
    ))
);

CREATE TABLE IF NOT EXISTS shared_access_logs (
    id BIGSERIAL PRIMARY KEY,
    log_id VARCHAR(255) UNIQUE NOT NULL,
    tenant_id VARCHAR(255) NOT NULL,
    workspace_id VARCHAR(255) NOT NULL,
    
    requesting_agent VARCHAR(255) NOT NULL,
    target_namespace VARCHAR(500) NOT NULL,
    access_type VARCHAR(50) NOT NULL,
    
    permission_checked BOOLEAN,
    access_granted BOOLEAN,
    denial_reason TEXT,
    
    request_id VARCHAR(255),
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    
    CONSTRAINT valid_access_type CHECK (access_type IN ('read', 'write'))
);

CREATE TABLE IF NOT EXISTS request_traces (
    id BIGSERIAL PRIMARY KEY,
    request_id VARCHAR(255) UNIQUE NOT NULL,
    tenant_id VARCHAR(255) NOT NULL,
    workspace_id VARCHAR(255) NOT NULL,
    
    agent_name VARCHAR(255) NOT NULL,
    
    llm_route VARCHAR(255),
    reranker_model VARCHAR(255),
    
    sources_considered INTEGER DEFAULT 0,
    sources_returned INTEGER DEFAULT 0,
    
    recall_breakdown JSONB DEFAULT '{}',
    degradation_info JSONB DEFAULT '[]',
    
    write_actions JSONB DEFAULT '[]',
    
    timing_ms JSONB DEFAULT '{}',
    
    error_message TEXT,
    error_type VARCHAR(255),
    
    started_at TIMESTAMP WITH TIME ZONE NOT NULL,
    completed_at TIMESTAMP WITH TIME ZONE,
    duration_ms INTEGER
);

CREATE TABLE IF NOT EXISTS error_events (
    id BIGSERIAL PRIMARY KEY,
    event_id VARCHAR(255) UNIQUE NOT NULL,
    tenant_id VARCHAR(255) NOT NULL,
    workspace_id VARCHAR(255) NOT NULL,
    
    request_id VARCHAR(255),
    agent_name VARCHAR(255),
    
    error_type VARCHAR(255) NOT NULL,
    error_message TEXT NOT NULL,
    error_category VARCHAR(100),
    
    stack_trace TEXT,
    context JSONB,
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_audit_logs_agent ON audit_logs(agent_name);
CREATE INDEX idx_audit_logs_request ON audit_logs(request_id);
CREATE INDEX idx_audit_logs_created ON audit_logs(created_at DESC);

CREATE INDEX idx_shared_access_logs_agent ON shared_access_logs(requesting_agent);
CREATE INDEX idx_shared_access_logs_namespace ON shared_access_logs(target_namespace);
CREATE INDEX idx_shared_access_logs_created ON shared_access_logs(created_at DESC);

CREATE INDEX idx_request_traces_agent ON request_traces(agent_name);
CREATE INDEX idx_request_traces_started ON request_traces(started_at DESC);

CREATE INDEX idx_error_events_request ON error_events(request_id);
CREATE INDEX idx_error_events_type ON error_events(error_type);
CREATE INDEX idx_error_events_created ON error_events(created_at DESC);

COMMENT ON TABLE audit_logs IS 'Audit trail for write operations and permission checks';
COMMENT ON TABLE shared_access_logs IS 'Audit trail for cross-namespace access attempts';
COMMENT ON TABLE request_traces IS 'Performance and execution traces for requests';
COMMENT ON TABLE error_events IS 'Error events for monitoring and debugging';
