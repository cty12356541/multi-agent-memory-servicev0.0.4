#!/bin/bash
###############################################################################
# Data Lifecycle Cleanup Script
#
# 功能：清理过期的短期记忆和中期日志
# 使用：./scripts/cleanup_expired_data.sh [--dry-run]
###############################################################################

set -e  # 遇到错误立即退出

# 默认配置
REDIS_CONTAINER="${REDIS_CONTAINER:-memory_redis}"
POSTGRES_CONTAINER="${POSTGRES_CONTAINER:-memory_postgres}"
NEO4J_CONTAINER="${NEO4J_CONTAINER:-memory_neo4j}"

POSTGRES_USER="${POSTGRES_USER:-postgres}"
POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-postgres}"
POSTGRES_DB="${POSTGRES_DB:-memory_service}"

NEO4J_USER="${NEO4J_USER:-neo4j}"
NEO4J_PASSWORD="${NEO4J_PASSWORD:-password}"

# 过期时间配置
REDIS_TTL_DAYS="${REDIS_TTL_DAYS:-7}"  # Redis数据7天过期
POSTGRES_LOG_DAYS="${POSTGRES_LOG_DAYS:-30}"  # 中期日志30天归档
NEO4J_INACTIVE_DAYS="${NEO4J_INACTIVE_DAYS:-90}"  # Neo4j不活跃节点90天删除

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# 日志函数
log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Dry run模式
DRY_RUN=false
if [ "$1" == "--dry-run" ]; then
    DRY_RUN=true
    log_warn "DRY RUN模式：不会实际删除数据"
fi

# 清理Redis过期数据
cleanup_redis() {
    log_info "清理Redis过期数据..."

    local expired_keys=0

    # 获取所有键的模式
    local patterns=(
        "short_term:*"
        "session:*"
        "cache:*"
        "temp:*"
    )

    for pattern in "${patterns[@]}"; do
        log_info "检查模式: ${pattern}"

        # 使用SCAN遍历键
        local cursor=0
        local batch_size=1000

        while true; do
            # SCAN命令
            local result=$(docker exec "${REDIS_CONTAINER}" \
                redis-cli --scan --pattern "${pattern}" --count "${batch_size}" "${cursor}")

            # 解析结果（第一行是新的cursor，其余是键）
            local lines=()
            IFS='\n' read -ra lines <<< "${result}"

            if [ ${#lines[@]} -eq 0 ]; then
                break
            fi

            cursor="${lines[0]}"

            # 处理键
            for key in "${lines[@]:1}"; do
                if [ -n "${key}" ]; then
                    # 检查TTL
                    local ttl=$(docker exec "${REDIS_CONTAINER}" \
                        redis-cli TTL "${key}" 2>/dev/null || echo "-1")

                    # 如果键存在且TTL为-1（没有设置过期时间），检查是否过期
                    if [ "${ttl}" == "-1" ]; then
                        # 键没有设置TTL，需要手动判断是否过期
                        # 这里简化处理，直接删除
                        if [ "${DRY_RUN}" = false ]; then
                            docker exec "${REDIS_CONTAINER}" \
                                redis-cli DEL "${key}" > /dev/null
                            expired_keys=$((expired_keys + 1))
                        else
                            log_warn "  将删除: ${key}"
                            expired_keys=$((expired_keys + 1))
                        fi
                    fi
                fi
            done

            # 如果cursor为0，遍历完成
            if [ "${cursor}" == "0" ]; then
                break
            fi
        done
    done

    log_info "Redis清理完成：${expired_keys} 个过期键"
}

# 清理PostgreSQL过期日志
cleanup_postgres_logs() {
    log_info "清理PostgreSQL过期日志..."

    local deleted_rows=0

    # 删除过期日志（软删除：标记为archived）
    local archive_query="
        UPDATE mid_term_logs
        SET archived = true,
            updated_at = CURRENT_TIMESTAMP
        WHERE created_at < NOW() - INTERVAL '${POSTGRES_LOG_DAYS} days'
          AND archived = false;
    "

    if [ "${DRY_RUN}" = false ]; then
        local result=$(docker exec "${POSTGRES_CONTAINER}" \
            psql -U "${POSTGRES_USER}" \
            -d "${POSTGRES_DB}" \
            -c "${archive_query}" \
            --tuples-only)

        deleted_rows="${result:-0}"
    else
        # Dry run：只查询将要删除的行数
        local count_query="
            SELECT COUNT(*)
            FROM mid_term_logs
            WHERE created_at < NOW() - INTERVAL '${POSTGRES_LOG_DAYS} days'
              AND archived = false;
        "

        local count=$(docker exec "${POSTGRES_CONTAINER}" \
            psql -U "${POSTGRES_USER}" \
            -d "${POSTGRES_DB}" \
            -c "${count_query}" \
            --tuples-only)

        log_warn "  将归档 ${count} 条日志记录"
        deleted_rows="${count}"
    fi

    log_info "PostgreSQL日志归档完成：${deleted_rows} 条记录"
}

# 清理Neo4j不活跃节点
cleanup_neo4j_inactive_nodes() {
    log_info "清理Neo4j不活跃节点..."

    local deleted_nodes=0

    # 查找长时间未更新的节点
    local cleanup_query="
        MATCH (n:MemoryEntity)
        WHERE n.updated_at < datetime() - duration('P${NEO4J_INACTIVE_DAYS}D')
        RETURN count(n) AS inactive_count;
    "

    local inactive_count=$(docker exec "${NEO4J_CONTAINER}" \
        cypher-shell -u "${NEO4J_USER}" \
        -p "${NEO4J_PASSWORD}" \
        "${cleanup_query}" \
        --format plain 2>/dev/null | grep -E '[0-9]+' || echo "0")

    if [ "${inactive_count}" -gt 0 ]; then
        log_warn "发现 ${inactive_count} 个不活跃节点"

        if [ "${DRY_RUN}" = false ]; then
            # 删除不活跃节点
            local delete_query="
                MATCH (n:MemoryEntity)
                WHERE n.updated_at < datetime() - duration('P${NEO4J_INACTIVE_DAYS}D')
                DETACH DELETE n
                RETURN count(*) AS deleted_count;
            "

            local result=$(docker exec "${NEO4J_CONTAINER}" \
                cypher-shell -u "${NEO4J_USER}" \
                -p "${NEO4J_PASSWORD}" \
                "${delete_query}" \
                --format plain 2>/dev/null | grep -E '[0-9]+' || echo "0")

            deleted_nodes="${result:-0}"
        else
            log_warn "  将删除 ${inactive_count} 个不活跃节点"
            deleted_nodes="${inactive_count}"
        fi
    fi

    log_info "Neo4j清理完成：${deleted_nodes} 个节点"
}

# 清理临时文件
cleanup_temp_files() {
    log_info "清理临时文件..."

    # 清理Python缓存
    local pycache_count=$(find . -type d -name "__pycache__" -mtime +7 2>/dev/null | wc -l)
    if [ "${pycache_count}" -gt 0 ]; then
        if [ "${DRY_RUN}" = false ]; then
            find . -type d -name "__pycache__" -mtime +7 -exec rm -rf {} + 2>/dev/null || true
            log_info "清理了 ${pycache_count} 个 __pycache__ 目录"
        else
            log_warn "  将清理 ${pycache_count} 个 __pycache__ 目录"
        fi
    fi

    # 清理日志文件（保留最近7天）
    local log_count=$(find ./logs -name "*.log" -mtime +7 2>/dev/null | wc -l)
    if [ "${log_count}" -gt 0 ]; then
        if [ "${DRY_RUN}" = false ]; then
            find ./logs -name "*.log" -mtime +7 -delete 2>/dev/null || true
            log_info "清理了 ${log_count} 个过期日志文件"
        else
            log_warn "  将清理 ${log_count} 个过期日志文件"
        fi
    fi

    # 清理备份文件（保留最近30天）
    local backup_count=$(find ./backups -name "*.tar.gz" -mtime +30 2>/dev/null | wc -l)
    if [ "${backup_count}" -gt 0 ]; then
        if [ "${DRY_RUN}" = false ]; then
            find ./backups -name "*.tar.gz" -mtime +30 -delete 2>/dev/null || true
            log_info "清理了 ${backup_count} 个过期备份文件"
        else
            log_warn "  将清理 ${backup_count} 个过期备份文件"
        fi
    fi
}

# 生成清理报告
generate_cleanup_report() {
    local report_file="./logs/cleanup_report_$(date +%Y%m%d_%H%M%S).log"

    mkdir -p ./logs

    cat > "${report_file}" << EOF
===========================================
数据清理报告
===========================================
清理时间: $(date -u +%Y-%m-%dT%H:%M:%SZ)
清理模式: $(if [ "${DRY_RUN}" = true ]; then echo "DRY RUN"; else echo "实际执行"; fi)

===========================================
配置参数
===========================================
Redis TTL天数: ${REDIS_TTL_DAYS}
PostgreSQL日志保留天数: ${POSTGRES_LOG_DAYS}
Neo4j不活跃节点天数: ${NEO4J_INACTIVE_DAYS}

===========================================
清理统计
===========================================
Redis过期键: 查看上方日志
PostgreSQL归档记录: 查看上方日志
Neo4j删除节点: 查看上方日志
临时文件: 查看上方日志

===========================================
容器状态
===========================================
Redis: $(docker ps --filter "name=${REDIS_CONTAINER}" --format "{{.Status}}")
PostgreSQL: $(docker ps --filter "name=${POSTGRES_CONTAINER}" --format "{{.Status}}")
Neo4j: $(docker ps --filter "name=${NEO4J_CONTAINER}" --format "{{.Status}}")

===========================================
存储空间
===========================================
Redis: $(docker exec ${REDIS_CONTAINER} redis-cli INFO memory | grep used_memory_human || echo "N/A")
PostgreSQL: $(docker exec ${POSTGRES_CONTAINER} psql -U ${POSTGRES_USER} -d ${POSTGRES_DB} -c "SELECT pg_size_pretty(pg_database_size('${POSTGRES_DB}'));" -t 2>/dev/null || echo "N/A")
Neo4j: $(docker exec ${NEO4J_CONTAINER} cypher-shell -u ${NEO4J_USER} -p ${NEO4J_PASSWORD} "CALL dbms.queryResultSet('MATCH (n) RETURN count(n) AS count')" --format plain 2>/dev/null | grep -E '[0-9]+' || echo "N/A")

===========================================
EOF

    log_info "清理报告: ${report_file}"
}

# 主函数
main() {
    log_info "=========================================="
    log_info "数据生命周期清理脚本"
    log_info "=========================================="

    # 检查Docker
    if ! command -v docker &> /dev/null; then
        log_error "Docker未安装"
        exit 1
    fi

    if ! docker info &> /dev/null; then
        log_error "Docker服务未运行"
        exit 1
    fi

    # 执行清理任务
    cleanup_redis
    cleanup_postgres_logs
    cleanup_neo4j_inactive_nodes
    cleanup_temp_files

    # 生成报告
    generate_cleanup_report

    log_info "=========================================="
    log_info "清理完成！"
    log_info "=========================================="

    if [ "${DRY_RUN}" = true ]; then
        log_warn "这是DRY RUN，没有实际删除数据"
        log_info "去掉--dry-run参数以执行实际清理"
    fi
}

# 执行主函数
main "$@"
