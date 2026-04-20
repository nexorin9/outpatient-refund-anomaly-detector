#!/bin/bash
# -*- coding: utf-8 -*-
#
# 门诊退费异常检测 - 快速运行脚本
#
# 用法:
#   ./scripts/run_detection.sh [OPTIONS]
#
# 示例:
#   ./scripts/run_detection.sh --input data/sample_refunds.json
#   ./scripts/run_detection.sh -i data/sample_refunds.json -o report.html -f html
#   ./scripts/run_detection.sh --input data/sample_refunds.json --rules equal_refund large_refund
#

set -e

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
DATA_DIR="$PROJECT_DIR/data"

# 默认参数
INPUT_FILE="$DATA_DIR/sample_refunds.json"
OUTPUT_FILE=""
FORMAT="json"
RULES=""
VERBOSE=""

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}  门诊退费异常检测系统${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""

# 解析参数
while [[ $# -gt 0 ]]; do
    case $1 in
        -i|--input)
            INPUT_FILE="$2"
            shift 2
            ;;
        -o|--output)
            OUTPUT_FILE="$2"
            shift 2
            ;;
        -f|--format)
            FORMAT="$2"
            shift 2
            ;;
        -r|--rules)
            RULES="$2"
            shift 2
            ;;
        -v|--verbose)
            VERBOSE="--verbose"
            shift
            ;;
        -h|--help)
            echo "用法: $0 [OPTIONS]"
            echo ""
            echo "选项:"
            echo "  -i, --input FILE     输入数据文件 (默认: data/sample_refunds.json)"
            echo "  -o, --output FILE    输出文件路径"
            echo "  -f, --format FMT    输出格式: json, csv, html (默认: json)"
            echo "  -r, --rules RULES   指定规则: equal_refund, high_freq_refund, refund_then_charge, large_refund, abnormal_time"
            echo "  -v, --verbose       详细输出模式"
            echo "  -h, --help          显示帮助信息"
            exit 0
            ;;
        *)
            echo -e "${RED}未知参数: $1${NC}"
            exit 1
            ;;
    esac
done

# 检查输入文件
if [ ! -f "$INPUT_FILE" ]; then
    echo -e "${RED}错误: 输入文件不存在: $INPUT_FILE${NC}"
    echo ""
    echo "提示: 请先运行以下命令生成测试数据:"
    echo "  python -m src.data_simulator --output data/sample_refunds.json --normal 100 --anomaly 80"
    exit 1
fi

# 构建命令
CMD="python -m src.anomaly_detector --input \"$INPUT_FILE\""

if [ -n "$OUTPUT_FILE" ]; then
    CMD="$CMD --output \"$OUTPUT_FILE\""
fi

if [ -n "$FORMAT" ]; then
    CMD="$CMD --format $FORMAT"
fi

if [ -n "$RULES" ]; then
    CMD="$CMD --rules $RULES"
fi

if [ -n "$VERBOSE" ]; then
    CMD="$CMD --verbose"
fi

# 执行
echo -e "${YELLOW}执行命令:${NC}"
echo "  $CMD"
echo ""
echo -e "${GREEN}开始检测...${NC}"
echo ""

eval $CMD

EXIT_CODE=$?

if [ $EXIT_CODE -eq 0 ]; then
    echo ""
    echo -e "${GREEN}检测完成!${NC}"
else
    echo ""
    echo -e "${RED}检测失败，退出码: $EXIT_CODE${NC}"
fi

exit $EXIT_CODE
