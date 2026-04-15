#!/bin/bash
###############################################################################
# PostgreSQL Restore Script
#
# 功能：从备份文件恢复PostgreSQL数据库
# 使用：./scripts/restore_postgres.sh <backup_file>
###############################################################################

set -e  # 遇到错误立即退出

# 配置
POSTGRES_CONTAINER="${POSTGRES_CONTAINER:-memory_postgres}"
POSTGRES_USER="${POSTGRES_USER:-postgres}"
POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-postgres}"
POSTGRES_DB="${POSTGRES_DB:-memory_service}"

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

# 检查备份文件
check_backup_file() {
    local backup_file="$1"

    if [ ! -f "${backup_file}" ]; then
        log_error "备份文件不存在: ${backup_file}"
        exit 1
    fi

    log_info "备份文件: ${backup_file}"

    # 检查文件是否为gzip压缩
    if [[ "${backup_file}" == *.gz ]]; then
        log_info "检测到压缩备份"
    fi
}

# 清空当前数据库
clear_database() {
    log_warn "清空当前数据库..."

    local response
    read -p "确定要清空当前数据库吗？这将删除所有数据！(yes/no): " response

    if [ "${response}" != "yes" ]; then
        log_info "取消清空操作"
        return 1
    fi

    # 删除所有表（小心使用！）
    local drop_tables="
        DROP TABLE IF EXISTS mid_term_logs CASCADE;
        DROP TABLE IF EXISTS long_term_facts CASCADE;
        DROP TABLE IF EXISTS vector_embeddings CASCADE;
    "

    echo "${drop_tables}" | docker exec -i "${POSTGRES_CONTAINER}" \
        psql -U "${POSTGRES_USER}" \
        -d "${POSTGRES_DB}" || {
        log_error "清空数据库失败"
        return 1
    }

    log_info "数据库已清空"
}

# 恢复备份
restore_backup() {
    local backup_file="$1"

    log_info "开始恢复备份..."

    # 检查是否为压缩文件
    if [[ "${backup_file}" == *.gz ]]; then
        log_info "解压并恢复备份..."

        # 使用gunzip解压并通过管道传输到psql
        gunzip -c "${backup_file}" | docker exec -i "${POSTGRES_CONTAINER}" \
            psql -U "${POSTGRES_USER}" \
            -d "${POSTGRES_DB}" || {
            log_error "恢复失败"
            return 1
        }

        log_info "备份恢复完成"
    else
        log_info "恢复未压缩备份..."

        # 直接恢复SQL文件
        cat "${backup_file}" | docker exec -i "${POSTGRES_CONTAINER}" \
            psql -U "${POSTGRES_USER}" \
            -d "${POSTGRES_DB}" || {
            log_error "恢复失败"
            return 1
        }

        log_info "备份恢复完成"
    fi
}

# 验证恢复
verify_restore() {
    log_info "验证恢复结果..."

    # 检查表是否存在
    local tables=$(docker exec "${POSTGRES_CONTAINER}" \
        psql -U "${POSTGRES_USER}" \
        -d "${POSTGRES_DB}" \
        -c "\t" \
        -c "SELECT tablename FROM pg_tables WHERE schemaname='public';" \
        --format plain)

    log_info "恢复的表:"
    echo "${tables}"

    # 检查记录数
    local table_count=$(docker exec "${POSTGRES_CONTAINER}" \
        psql -U "${POSTGRES_USER}" \
        -d "${POSTGRES_DB}" \
        -c "
        SELECT
            schemaname,
            tablename,
            pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS size
        FROM pg_tables
        WHERE schemaname = 'public'
        ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC;
        " \
        --format plain)

    log_info "表大小:"
    echo "${table_count}"

    # 检查总记录数
    local total_records=$(docker exec "${POSTGRES_CONTAINER}" \
        psql -U "${POSTGRES_USER}" \
        -d "${POSTGRES_DB}" \
        -c "
        SELECT
            sum(n_live_tup) AS total_records
        FROM pg_stat_user_tables;
        " \
        --tuples-only \
        --format plain)

    log_info "总记录数: ${total_records:-0}"
}

# 创建恢复前备份
create_pre_restore_backup() {
    log_info "创建恢复前备份..."

    local backup_dir="./backups/postgres/pre_restore"
    mkdir -p "${backup_dir}"

    local timestamp=$(date +%Y%m%d_%H%M%S)
    local pre_backup="${backup_dir}/pre_restore_${timestamp}.sql"

    # 创建恢复前的备份
    docker exec "${POSTGRES_CONTAINER}" \
        pg_dump -U "${POSTGRES_USER}" \
        -d "${POSTGRES_DB}" \
        --no-owner \
        --no-acl > "${pre_backup}" 2>/dev/null || {
        log_warn "创建恢复前备份失败"
        return 1
    }

    log_info "恢复前备份: ${pre_backup}"

    # 压缩备份
    gzip "${pre_backup}"
    log_info "恢复前备份已压缩"
}

# 主函数
main() {
    local backup_file="$1"

    if [ -z "${backup_file}" ]; then
        log_error "请指定备份文件路径"
        echo "使用方法: $0 <backup_file>"
        exit 1
    fi

    log_info "=========================================="
    log_info "PostgreSQL 恢复脚本"
    log_info "=========================================="

    # 检查备份文件
    check_backup_file "${backup_file}"

    # 创建恢复前备份
    create_pre_restore_backup || {
        log_warn "无法创建恢复前备份，继续恢复..."
    }

    # 清空当前数据库
    clear_database || {
        log_warn "清空数据库失败，尝试强制恢复..."
    }

    # 恢复备份
    restore_backup "${backup_file}" || {
        log_error "恢复失败"
        exit 1
    }

    # 验证恢复
    verify_restore

    log_info "=========================================="
    log_info "恢复完成！"
    log_info "=========================================="
}

# 执行主函数
main "$@"
