#!/bin/bash
# -*- coding: utf-8 -*-
#
# 门诊退费异常检测 - API 服务启动脚本
#
# 用法:
#   ./scripts/run_api.sh [PORT]
#
# 示例:
#   ./scripts/run_api.sh          # 使用默认端口 3000
#   ./scripts/run_api.sh 8080    # 使用端口 8080
#

set -e

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

# 端口配置
DEFAULT_PORT=3000
PORT="${1:-$DEFAULT_PORT}"

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}  门诊退费异常检测 - API 服务${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""

# 检查端口是否被占用
if command -v lsof &> /dev/null; then
    if lsof -i ":$PORT" &> /dev/null; then
        echo -e "${YELLOW}警告: 端口 $PORT 已被占用${NC}"
        read -p "是否尝试终止占用进程? (y/N): " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Yy]$ ]]; then
            lsof -ti ":$PORT" | xargs kill -9 2>/dev/null || true
            echo -e "${GREEN}已终止占用进程${NC}"
        else
            echo -e "${YELLOW}使用其他端口或稍后重试${NC}"
            exit 1
        fi
    fi
fi

# 检查 API 文件是否存在
API_FILE="$PROJECT_DIR/dist/api.js"
if [ ! -f "$API_FILE" ]; then
    echo -e "${YELLOW}警告: API 文件不存在: $API_FILE${NC}"
    echo "正在尝试编译 TypeScript..."
    cd "$PROJECT_DIR"
    npm run build
    echo ""
fi

# 检查依赖
if [ ! -d "$PROJECT_DIR/node_modules" ]; then
    echo -e "${YELLOW}警告: node_modules 不存在${NC}"
    echo "正在安装依赖..."
    cd "$PROJECT_DIR"
    npm install
    echo ""
fi

# 启动服务
echo -e "${BLUE}启动 API 服务...${NC}"
echo ""
echo -e "${GREEN}服务地址:${NC}"
echo "  本地:  http://localhost:$PORT"
echo "  网络:  http://0.0.0.0:$PORT"
echo ""
echo -e "${GREEN}可用端点:${NC}"
echo "  GET  /api/stats           - 获取异常统计"
echo "  POST /api/analyze          - 提交数据进行分析"
echo "  GET  /api/results/:patientId - 获取特定患者异常"
echo "  POST /api/upload-image     - 上传票据图片"
echo "  GET  /api/health           - 健康检查"
echo "  GET  /api/config           - 获取当前配置"
echo "  PUT  /api/config           - 更新配置"
echo ""
echo -e "${YELLOW}按 Ctrl+C 停止服务${NC}"
echo ""

cd "$PROJECT_DIR"
node dist/api.js $PORT
