#!/bin/bash
###############################################################################
# PostgreSQL Backup Script
#
# 功能：备份PostgreSQL数据库到本地文件
# 使用：./scripts/backup_postgres.sh [output_dir]
###############################################################################

set -e  # 遇到错误立即退出

# 默认配置
DEFAULT_OUTPUT_DIR="./backups/postgres"
POSTGRES_CONTAINER="${POSTGRES_CONTAINER:-memory_postgres}"
POSTGRES_HOST="${POSTGRES_HOST:-localhost}"
POSTGRES_PORT="${POSTGRES_PORT:-5432}"
POSTGRES_USER="${POSTGRES_USER:-postgres}"
POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-postgres}"
POSTGRES_DB="${POSTGRES_DB:-memory_service}"

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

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

# 检查Docker容器是否运行
check_container() {
    if docker ps | grep -q "${POSTGRES_CONTAINER}"; then
        return 0
    else
        return 1
    fi
}

# 创建备份目录
create_backup_dir() {
    local output_dir="$1"
    mkdir -p "${output_dir}"
    log_info "备份目录: ${output_dir}"
}

# 使用pg_dump备份
backup_with_pg_dump() {
    local output_dir="$1"
    local timestamp=$(date +%Y%m%d_%H%M%S)
    local backup_file="${output_dir}/postgres_backup_${timestamp}.sql"

    log_info "开始PostgreSQL备份..."

    # 检查是否在Docker容器中运行
    if check_container; then
        log_info "检测到Docker容器，使用容器内备份..."

        # 使用docker exec执行pg_dump
        docker exec "${POSTGRES_CONTAINER}" \
            pg_dump -U "${POSTGRES_USER}" \
                   -d "${POSTGRES_DB}" \
                   --no-password \
                   --format=plain \
                   --no-owner \
                   --no-acl \
                   --verbose > "${backup_file}" 2>&1 || {
            log_error "PostgreSQL容器内备份失败"
            return 1
        }

        log_info "备份完成: ${backup_file}"
    else
        log_info "未检测到Docker容器，尝试直接连接..."

        # 使用pg_dump直接备份（需要pg_dump安装在宿主机）
        if command -v pg_dump &> /dev/null; then
            PGPASSWORD="${POSTGRES_PASSWORD}" \
            pg_dump -h "${POSTGRES_HOST}" \
                   -p "${POSTGRES_PORT}" \
                   -U "${POSTGRES_USER}" \
                   -d "${POSTGRES_DB}" \
                   --no-owner \
                   --no-acl \
                   --verbose > "${backup_file}" 2>&1 || {
                log_error "PostgreSQL直接备份失败"
                return 1
            }

            log_info "备份完成: ${backup_file}"
        else
            log_error "pg_dump未安装，无法执行备份"
            return 1
        fi
    fi

    # 创建备份元数据
    create_backup_metadata "${output_dir}" "${backup_file}" "${timestamp}"
}

# 创建备份元数据
create_backup_metadata() {
    local output_dir="$1"
    local backup_file="$2"
    local timestamp="$3"

    local metadata_file="${output_dir}/metadata_${timestamp}.json"

    # 获取备份文件大小
    local size=$(du -h "${backup_file}" | cut -f1)

    # 获取数据库大小（估计）
    local db_size="unknown"
    if check_container; then
        db_size=$(docker exec "${POSTGRES_CONTAINER}" \
                  psql -U "${POSTGRES_USER}" \
                       -d "${POSTGRES_DB}" \
                       -c "SELECT pg_size_pretty(pg_database_size('${POSTGRES_DB}'));" \
                       -t | tr -d ' ')
    fi

    cat > "${metadata_file}" << EOF
{
  "backup_file": "$(basename ${backup_file})",
  "timestamp": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "database": "${POSTGRES_DB}",
  "backup_size": "${size}",
  "database_size": "${db_size}",
  "backup_method": "pg_dump",
  "postgres_container": "${POSTGRES_CONTAINER}",
  "host": "${POSTGRES_HOST}",
  "port": "${POSTGRES_PORT}"
}
EOF

    log_info "元数据已保存: ${metadata_file}"
}

# 压缩备份文件
compress_backup() {
    local output_dir="$1"

    log_info "压缩备份文件..."

    # 查找最新的SQL备份文件
    local latest_backup=$(ls -t "${output_dir}"/postgres_backup_*.sql 2>/dev/null | head -n 1)

    if [ -n "${latest_backup}" ]; then
        local compressed_file="${latest_backup}.gz"

        # 使用gzip压缩
        gzip "${latest_backup}"

        log_info "备份已压缩: ${compressed_file}"

        # 显示文件大小
        local size=$(du -h "${compressed_file}" | cut -f1)
        log_info "压缩后大小: ${size}"
    else
        log_warn "未找到需要压缩的备份文件"
    fi
}

# 清理旧备份
cleanup_old_backups() {
    local output_dir="$1"
    local keep_days="${BACKUP_RETENTION_DAYS:-7}"

    log_info "清理 ${keep_days} 天前的旧备份..."

    # 删除超过保留期的备份文件
    find "${output_dir}" -name "postgres_backup_*.sql.gz" -mtime +${keep_days} -delete
    find "${output_dir}" -name "metadata_*.json" -mtime +${keep_days} -delete

    log_info "旧备份清理完成"
}

# 验证备份文件
validate_backup() {
    local output_dir="$1"

    log_info "验证备份文件..."

    # 查找最新的压缩备份
    local latest_backup=$(ls -t "${output_dir}"/postgres_backup_*.sql.gz 2>/dev/null | head -n 1)

    if [ -n "${latest_backup}" ]; then
        # 检查文件是否为有效的gzip文件
        if gzip -t "${latest_backup}" 2>/dev/null; then
            log_info "备份文件验证通过"

            # 显示备份文件内容的前几行（不解压）
            log_info "备份文件头部内容："
            zcat "${latest_backup}" | head -n 10
        else
            log_error "备份文件验证失败：不是有效的gzip文件"
            return 1
        fi
    else
        log_warn "未找到备份文件进行验证"
    fi
}

# 主函数
main() {
    local output_dir="${1:-$DEFAULT_OUTPUT_DIR}"

    log_info "=========================================="
    log_info "PostgreSQL 备份脚本"
    log_info "=========================================="

    # 检查Docker是否安装
    if ! command -v docker &> /dev/null; then
        log_error "Docker未安装，无法执行备份"
        exit 1
    fi

    # 检查Docker服务是否运行
    if ! docker info &> /dev/null; then
        log_error "Docker服务未运行"
        exit 1
    fi

    # 检查PostgreSQL容器是否运行
    if ! check_container; then
        log_error "PostgreSQL容器 '${POSTGRES_CONTAINER}' 未运行"
        exit 1
    fi

    # 创建备份目录
    create_backup_dir "${output_dir}"

    # 执行备份
    backup_with_pg_dump "${output_dir}"

    # 压缩备份
    compress_backup "${output_dir}"

    # 验证备份
    validate_backup "${output_dir}"

    # 清理旧备份
    cleanup_old_backups "${output_dir}"

    log_info "=========================================="
    log_info "备份完成！"
    log_info "=========================================="
}

# 执行主函数
main "$@"
