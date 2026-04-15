#!/bin/bash
###############################################################################
# Neo4j Graph Backup Script
#
# 功能：备份Neo4j图数据到本地文件
# 使用：./scripts/backup_neo4j.sh [output_dir]
###############################################################################

set -e  # 遇到错误立即退出

# 默认配置
DEFAULT_OUTPUT_DIR="./backups/neo4j"
NEO4J_CONTAINER="${NEO4J_CONTAINER:-memory_neo4j}"
NEO4J_HOST="${NEO4J_HOST:-localhost}"
NEO4J_PORT="${NEO4J_PORT:-7687}"
NEO4J_USER="${NEO4J_USER:-neo4j}"
NEO4J_PASSWORD="${NEO4J_PASSWORD:-password}"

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
    if docker ps | grep -q "${NEO4J_CONTAINER}"; then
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

# 使用Neo4j Admin备份
backup_with_admin() {
    local output_dir="$1"
    local timestamp=$(date +%Y%m%d_%H%M%S)
    local backup_name="neo4j_backup_${timestamp}"

    log_info "开始Neo4j备份..."

    # 检查是否在Docker容器中运行
    if check_container; then
        log_info "检测到Docker容器，使用容器内备份..."

        docker exec "${NEO4J_CONTAINER}" \
            neo4j-admin database dump \
            --to-path="/tmp/${backup_name}" \
            neo4j || {
                log_error "Neo4j容器内备份失败"
                return 1
            }

        # 从容器复制备份文件到宿主机
        docker cp "${NEO4J_CONTAINER}:/tmp/${backup_name}" "${output_dir}/"

        # 清理容器内临时文件
        docker exec "${NEO4J_CONTAINER}" rm -rf "/tmp/${backup_name}"

        log_info "备份完成: ${output_dir}/${backup_name}"
    else
        log_warn "未检测到Docker容器，尝试直接连接..."

        # 使用cypher-shell备份（备选方案）
        backup_with_cypher "${output_dir}" "${backup_name}"
    fi
}

# 使用Cypher查询备份（备选方案）
backup_with_cypher() {
    local output_dir="$1"
    local backup_name="$2"

    log_info "使用Cypher查询备份..."

    # 创建备份数据目录
    local backup_path="${output_dir}/${backup_name}"
    mkdir -p "${backup_path}"

    # 导出节点和关系
    cat > "${backup_path}/backup_query.cypher" << 'EOF'
// 备份所有节点和关系
CALL apoc.export.csv.all({fileName: "nodes.csv", writeNodeProperties: true}, {});
EOF

    # 使用cypher-shell执行备份
    if command -v cypher-shell &> /dev/null; then
        cypher-shell -a "bolt://${NEO4J_HOST}:${NEO4J_PORT}" \
                     -u "${NEO4J_USER}" \
                     -p "${NEO4J_PASSWORD}" \
                     -f "${backup_path}/backup_query.cypher" \
                     > "${backup_path}/backup_log.txt" 2>&1 || {
            log_warn "Cypher-shell备份失败，可能需要apoc插件"
        }
    else
        log_warn "cypher-shell未安装，跳过查询备份"
    fi

    # 备份元数据
    cat > "${backup_path}/metadata.json" << EOF
{
  "backup_name": "${backup_name}",
  "timestamp": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "neo4j_version": "$(docker exec "${NEO4J_CONTAINER}" cypher-shell --version 2>/dev/null || echo 'unknown')",
  "backup_method": "cypher_export"
}
EOF

    log_info "备份数据已保存到: ${backup_path}"
}

# 压缩备份文件
compress_backup() {
    local output_dir="$1"

    log_info "压缩备份文件..."

    # 查找最新的备份目录
    local latest_backup=$(ls -t "${output_dir}" | head -n 1)

    if [ -n "${latest_backup}" ]; then
        local backup_path="${output_dir}/${latest_backup}"
        local compressed_file="${backup_path}.tar.gz"

        tar -czf "${compressed_file}" -C "${output_dir}" "${latest_backup}"

        # 删除未压缩的备份
        rm -rf "${backup_path}"

        log_info "备份已压缩: ${compressed_file}"

        # 显示文件大小
        local size=$(du -h "${compressed_file}" | cut -f1)
        log_info "备份大小: ${size}"
    fi
}

# 清理旧备份
cleanup_old_backups() {
    local output_dir="$1"
    local keep_days="${BACKUP_RETENTION_DAYS:-7}"

    log_info "清理 ${keep_days} 天前的旧备份..."

    # 删除超过保留期的备份文件
    find "${output_dir}" -name "*.tar.gz" -mtime +${keep_days} -delete

    log_info "旧备份清理完成"
}

# 主函数
main() {
    local output_dir="${1:-$DEFAULT_OUTPUT_DIR}"

    log_info "=========================================="
    log_info "Neo4j 备份脚本"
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

    # 检查Neo4j容器是否运行
    if ! check_container; then
        log_error "Neo4j容器 '${NEO4J_CONTAINER}' 未运行"
        exit 1
    fi

    # 创建备份目录
    create_backup_dir "${output_dir}"

    # 执行备份
    backup_with_admin "${output_dir}"

    # 压缩备份
    compress_backup "${output_dir}"

    # 清理旧备份
    cleanup_old_backups "${output_dir}"

    log_info "=========================================="
    log_info "备份完成！"
    log_info "=========================================="
}

# 执行主函数
main "$@"
