#!/bin/bash
###############################################################################
# Neo4j Restore Script
#
# 功能：从备份文件恢复Neo4j图数据
# 使用：./scripts/restore_neo4j.sh <backup_file>
###############################################################################

set -e  # 遇到错误立即退出

# 配置
NEO4J_CONTAINER="${NEO4J_CONTAINER:-memory_neo4j}"
NEO4J_USER="${NEO4J_USER:-neo4j}"
NEO4J_PASSWORD="${NEO4J_PASSWORD:-password}"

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
}

# 停止Neo4j容器
stop_neo4j() {
    log_info "停止Neo4j容器..."

    if docker ps | grep -q "${NEO4J_CONTAINER}"; then
        docker stop "${NEO4J_CONTAINER}"
        log_info "Neo4j容器已停止"
    else
        log_warn "Neo4j容器未运行"
    fi
}

# 启动Neo4j容器
start_neo4j() {
    log_info "启动Neo4j容器..."

    if ! docker ps | grep -q "${NEO4J_CONTAINER}"; then
        docker start "${NEO4J_CONTAINER}"
        log_info "等待Neo4j启动..."

        # 等待Neo4j启动
        local max_attempts=30
        local attempt=0

        while [ $attempt -lt $max_attempts ]; do
            if docker exec "${NEO4J_CONTAINER}" \
                cypher-shell -u "${NEO4J_USER}" \
                -p "${NEO4J_PASSWORD}" \
                "RETURN 1" &> /dev/null; then
                log_info "Neo4j已启动"
                return 0
            fi

            attempt=$((attempt + 1))
            sleep 2
        done

        log_error "Neo4j启动超时"
        return 1
    else
        log_info "Neo4j容器已运行"
    fi
}

# 清空当前数据库
clear_database() {
    log_warn "清空当前数据库..."

    local response
    read -p "确定要清空当前数据库吗？(yes/no): " response

    if [ "${response}" != "yes" ]; then
        log_info "取消清空操作"
        return 1
    fi

    # 删除所有节点和关系
    docker exec "${NEO4J_CONTAINER}" \
        cypher-shell -u "${NEO4J_USER}" \
        -p "${NEO4J_PASSWORD}" \
        "MATCH (n) DETACH DELETE n;" || {
        log_error "清空数据库失败"
        return 1
    }

    log_info "数据库已清空"
}

# 恢复备份
restore_backup() {
    local backup_file="$1"

    log_info "开始恢复备份..."

    # 检查是否是压缩文件
    if [[ "${backup_file}" == *.tar.gz ]]; then
        log_info "检测到压缩备份，解压中..."

        # 解压到临时目录
        local temp_dir=$(mktemp -d)
        tar -xzf "${backup_file}" -C "${temp_dir}"

        # 查找解压后的备份目录
        local backup_dir=$(ls -t "${temp_dir}" | head -n 1)
        local backup_path="${temp_dir}/${backup_dir}"

        log_info "解压完成: ${backup_path}"

        # 使用neo4j-admin load恢复
        docker exec "${NEO4J_CONTAINER}" \
            neo4j-admin database load \
            --from-path="/tmp/restore" \
            neo4j || {
            log_error "恢复失败"
            rm -rf "${temp_dir}"
            return 1
        }

        # 清理临时文件
        rm -rf "${temp_dir}"

    elif [[ "${backup_file}" == *.sql ]]; then
        log_error "不支持的备份格式：.sql文件适用于PostgreSQL"
        return 1

    else
        log_error "未知的备份格式"
        return 1
    fi

    log_info "备份恢复完成"
}

# 验证恢复
verify_restore() {
    log_info "验证恢复结果..."

    # 检查节点数
    local node_count=$(docker exec "${NEO4J_CONTAINER}" \
        cypher-shell -u "${NEO4J_USER}" \
        -p "${NEO4J_PASSWORD}" \
        "MATCH (n) RETURN count(n) AS count;" \
        --format plain)

    log_info "节点总数: ${node_count}"

    # 检查关系数
    local rel_count=$(docker exec "${NEO4J_CONTAINER}" \
        cypher-shell -u "${NEO4J_USER}" \
        -p "${NEO4J_PASSWORD}" \
        "MATCH ()-[r]->() RETURN count(r) AS count;" \
        --format plain)

    log_info "关系总数: ${rel_count}"

    if [ "${node_count}" -gt 0 ] || [ "${rel_count}" -gt 0 ]; then
        log_info "恢复验证成功"
        return 0
    else
        log_warn "恢复后数据库为空"
        return 1
    fi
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
    log_info "Neo4j 恢复脚本"
    log_info "=========================================="

    # 检查备份文件
    check_backup_file "${backup_file}"

    # 停止Neo4j
    stop_neo4j

    # 清空当前数据库
    clear_database || {
        log_warn "清空数据库失败，继续恢复..."
    }

    # 恢复备份
    restore_backup "${backup_file}" || {
        log_error "恢复失败"
        exit 1
    }

    # 启动Neo4j
    start_neo4j || {
        log_error "启动Neo4j失败"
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
