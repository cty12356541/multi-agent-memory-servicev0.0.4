CREATE TABLE IF NOT EXISTS mid_term_logs (
    id BIGSERIAL PRIMARY KEY,
    event_id VARCHAR(255) UNIQUE NOT NULL,
    tenant_id VARCHAR(255) NOT NULL,
    workspace_id VARCHAR(255) NOT NULL,
    agent_name VARCHAR(255) NOT NULL,
    team_id VARCHAR(255),
    session_id VARCHAR(255),
    task_id VARCHAR(255),
    
    event_type VARCHAR(100) NOT NULL,
    importance_score FLOAT DEFAULT 0.5,
    visibility_scope VARCHAR(50) DEFAULT 'private',
    promotion_status VARCHAR(50) DEFAULT 'not_promoted',
    
    source_text TEXT,
    structured_payload JSONB,
    caused_by VARCHAR(255),
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    
    CONSTRAINT valid_event_type CHECK (event_type IN (
        'goal_received', 'plan_created', 'tool_called', 'tool_result_summarized',
        'memory_recall_hit', 'decision_made', 'task_completed', 'task_failed',
        'handoff_to_agent', 'shared_context_written', 'knowledge_promoted'
    )),
    CONSTRAINT valid_visibility CHECK (visibility_scope IN ('private', 'team', 'global')),
    CONSTRAINT valid_promotion CHECK (promotion_status IN ('not_promoted', 'promoted', 'skip_promotion'))
);

CREATE INDEX IF NOT EXISTS idx_mid_term_logs_event_id ON mid_term_logs(event_id);
CREATE INDEX IF NOT EXISTS idx_mid_term_logs_tenant_workspace ON mid_term_logs(tenant_id, workspace_id);
CREATE INDEX IF NOT EXISTS idx_mid_term_logs_agent ON mid_term_logs(agent_name);
CREATE INDEX IF NOT EXISTS idx_mid_term_logs_team ON mid_term_logs(team_id) WHERE team_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_mid_term_logs_session ON mid_term_logs(session_id) WHERE session_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_mid_term_logs_task ON mid_term_logs(task_id) WHERE task_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_mid_term_logs_event_type ON mid_term_logs(event_type);
CREATE INDEX IF NOT EXISTS idx_mid_term_logs_importance ON mid_term_logs(importance_score);
CREATE INDEX IF NOT EXISTS idx_mid_term_logs_created_at ON mid_term_logs(created_at DESC);

COMMENT ON TABLE mid_term_logs IS 'Append-only behavior event logs for mid-term memory';
COMMENT ON COLUMN mid_term_logs.event_id IS 'Globally unique event identifier';
COMMENT ON COLUMN mid_term_logs.structured_payload IS 'Additional structured data related to the event';
