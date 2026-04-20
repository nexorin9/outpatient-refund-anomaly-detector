#!/bin/bash
# =============================================================================
# 门诊退费异常检测系统 - 集成测试脚本
# =============================================================================
# 测试流程：生成模拟数据 → Python 检测 → TypeScript CLI 输出 → HTML 报告
# =============================================================================

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 项目根目录
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

# 测试输出目录
TEST_OUTPUT_DIR="data/integration_test_output"
REPORTS_DIR="data/integration_test_reports"

# 日志文件
LOG_FILE="tests/integration_test.log"

# 计数器
PASSED=0
FAILED=0

# -----------------------------------------------------------------------------
# 辅助函数
# -----------------------------------------------------------------------------

log_info() {
    echo -e "${BLUE}[INFO]${NC} $1" | tee -a "$LOG_FILE"
}

log_success() {
    echo -e "${GREEN}[PASS]${NC} $1" | tee -a "$LOG_FILE"
    ((PASSED++))
}

log_fail() {
    echo -e "${RED}[FAIL]${NC} $1" | tee -a "$LOG_FILE"
    ((FAILED++))
}

log_section() {
    echo "" | tee -a "$LOG_FILE"
    echo -e "${YELLOW}============================================================================${NC}" | tee -a "$LOG_FILE"
    echo -e "${YELLOW}  $1${NC}" | tee -a "$LOG_FILE"
    echo -e "${YELLOW}============================================================================${NC}" | tee -a "$LOG_FILE"
    echo "" | tee -a "$LOG_FILE"
}

# 检查命令是否存在
check_command() {
    if ! command -v "$1" &> /dev/null; then
        log_fail "命令 $1 未找到，请先安装"
        return 1
    fi
    return 0
}

# 验证文件存在
check_file_exists() {
    if [ ! -f "$1" ]; then
        log_fail "文件不存在: $1"
        return 1
    fi
    return 0
}

# -----------------------------------------------------------------------------
# 测试环境准备
# -----------------------------------------------------------------------------

prepare_test_environment() {
    log_section "准备测试环境"

    # 创建测试输出目录
    mkdir -p "$TEST_OUTPUT_DIR"
    mkdir -p "$REPORTS_DIR"

    # 清空之前的测试数据
    rm -f "$TEST_OUTPUT_DIR"/*.json 2>/dev/null || true
    rm -f "$REPORTS_DIR"/*.html 2>/dev/null || true

    log_info "测试环境准备完成"
    log_info "  - 输出目录: $TEST_OUTPUT_DIR"
    log_info "  - 报告目录: $REPORTS_DIR"
}

# -----------------------------------------------------------------------------
# 测试1: 生成模拟数据
# -----------------------------------------------------------------------------

test_generate_sample_data() {
    log_section "测试1: 生成模拟数据"

    local input_file="$TEST_OUTPUT_DIR/test_refunds.json"

    log_info "运行 Python 数据生成器..."

    # 运行数据生成器（通过 main() 函数）
    python -c "
import sys
sys.path.insert(0, 'src')
import json
from data_simulator import generate_dataset

anomaly_counts = {
    'equal_refund': 10,
    'high_freq_refund': 10,
    'refund_then_charge': 10,
    'large_refund': 10,
}
data = generate_dataset(normal_count=50, anomaly_counts=anomaly_counts)

with open('$input_file', 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print(f'Generated {len(data)} records')
" >> "$LOG_FILE" 2>&1

    local py_exit_code=$?

    if [ $py_exit_code -eq 0 ] && check_file_exists "$input_file"; then
        log_success "模拟数据生成成功: $input_file"

        # 验证数据条数
        local record_count
        record_count=$(python -c "import json; print(len(json.load(open('$input_file', encoding='utf-8'))))" 2>/dev/null)
        log_info "生成记录数: $record_count"

        if [ "$record_count" -ge 40 ]; then
            log_success "数据条数验证通过: $record_count 条"
        else
            log_fail "数据条数不足: $record_count < 40"
        fi
    else
        log_fail "模拟数据生成失败"
    fi
}

# -----------------------------------------------------------------------------
# 测试2: Python检测引擎
# -----------------------------------------------------------------------------

test_python_detection() {
    log_section "测试2: Python检测引擎"

    local input_file="$TEST_OUTPUT_DIR/test_refunds.json"
    local output_file="$TEST_OUTPUT_DIR/python_anomalies.json"

    if ! check_file_exists "$input_file"; then
        log_fail "输入文件不存在，跳过Python检测测试"
        return 1
    fi

    log_info "运行 Python 异常检测引擎..."

    # 运行Python检测引擎
    export PYTHONPATH="$PROJECT_ROOT/src:$PYTHONPATH"
    python -m src.anomaly_detector \
        --input "$input_file" \
        --output "$output_file" \
        --format json \
        >> "$LOG_FILE" 2>&1

    local py_exit_code=$?

    if [ $py_exit_code -eq 0 ] && check_file_exists "$output_file"; then
        log_success "Python检测完成: $output_file"

        # 验证输出包含异常记录
        local anomaly_count
        anomaly_count=$(python -c "
import json
data = json.load(open('$output_file', encoding='utf-8'))
print(data.get('total_anomalies', data.get('totalAnomalies', 0)))
" 2>/dev/null || echo "0")

        log_info "检测到异常记录数: $anomaly_count"

        if [ "$anomaly_count" -gt 0 ]; then
            log_success "Python检测引擎验证通过: 检测到 $anomaly_count 条异常"
        else
            log_fail "Python检测引擎未检测到异常"
        fi
    else
        log_fail "Python检测引擎运行失败"
    fi
}

# -----------------------------------------------------------------------------
# 测试3: TypeScript CLI analyze 命令
# -----------------------------------------------------------------------------

test_typescript_cli_analyze() {
    log_section "测试3: TypeScript CLI analyze 命令"

    local input_file="$TEST_OUTPUT_DIR/test_refunds.json"

    if ! check_file_exists "$input_file"; then
        log_fail "输入文件不存在，跳过TypeScript CLI测试"
        return 1
    fi

    log_info "运行 TypeScript CLI analyze 命令..."

    # 确保dist目录存在
    if [ ! -f "dist/cli.js" ]; then
        log_info "编译TypeScript..."
        npm run build >> "$LOG_FILE" 2>&1 || {
            log_fail "TypeScript编译失败"
            return 1
        }
    fi

    # 运行CLI analyze命令
    node dist/cli.js analyze \
        --input "$input_file" \
        --format json \
        >> "$LOG_FILE" 2>&1

    local cli_exit_code=$?

    if [ $cli_exit_code -eq 0 ]; then
        log_success "TypeScript CLI analyze 命令执行成功"
    else
        log_fail "TypeScript CLI analyze 命令执行失败 (退出码: $cli_exit_code)"
    fi
}

# -----------------------------------------------------------------------------
# 测试4: TypeScript CLI report 命令
# -----------------------------------------------------------------------------

test_typescript_cli_report() {
    log_section "测试4: TypeScript CLI report 命令"

    local input_file="$TEST_OUTPUT_DIR/test_refunds.json"
    local report_file="$REPORTS_DIR/test_integration_report.html"

    if ! check_file_exists "$input_file"; then
        log_fail "输入文件不存在，跳过HTML报告生成测试"
        return 1
    fi

    log_info "运行 TypeScript CLI report 命令..."

    # 运行CLI report命令
    node dist/cli.js report \
        --input "$input_file" \
        --output "$report_file" \
        >> "$LOG_FILE" 2>&1

    local cli_exit_code=$?

    if [ $cli_exit_code -eq 0 ]; then
        log_success "TypeScript CLI report 命令执行成功"
    else
        log_fail "TypeScript CLI report 命令执行失败 (退出码: $cli_exit_code)"
        return 1
    fi

    # 验证HTML报告文件
    if check_file_exists "$report_file"; then
        log_success "HTML报告生成成功: $report_file"

        # 验证HTML包含必要元素
        local has_content=false
        if grep -q "异常" "$report_file" 2>/dev/null; then
            has_content=true
        fi

        if $has_content; then
            log_success "HTML报告内容验证通过"
        else
            log_fail "HTML报告内容为空或不包含异常信息"
        fi

        # 检查文件大小
        local file_size
        file_size=$(wc -c < "$report_file" 2>/dev/null || stat -f%z "$report_file" 2>/dev/null || echo "0")
        log_info "HTML报告文件大小: $file_size bytes"

        if [ "$file_size" -gt 1000 ]; then
            log_success "HTML报告文件大小验证通过"
        else
            log_fail "HTML报告文件过小，可能生成不完整"
        fi
    else
        log_fail "HTML报告文件未生成"
    fi
}

# -----------------------------------------------------------------------------
# 测试5: Python HTML报告生成
# -----------------------------------------------------------------------------

test_python_html_report() {
    log_section "测试5: Python HTML报告生成"

    local input_file="$TEST_OUTPUT_DIR/test_refunds.json"
    local report_file="$REPORTS_DIR/python_test_report.html"

    if ! check_file_exists "$input_file"; then
        log_fail "输入文件不存在，跳过Python HTML报告测试"
        return 1
    fi

    log_info "运行 Python HTML报告生成..."

    export PYTHONPATH="$PROJECT_ROOT/src:$PYTHONPATH"
    python -m src.anomaly_detector \
        --input "$input_file" \
        --output "$report_file" \
        --format html \
        >> "$LOG_FILE" 2>&1

    local py_exit_code=$?

    if [ $py_exit_code -eq 0 ] && check_file_exists "$report_file"; then
        log_success "Python HTML报告生成成功: $report_file"

        # 验证HTML内容
        if grep -q "异常" "$report_file" 2>/dev/null; then
            log_success "Python HTML报告内容验证通过"
        else
            log_fail "Python HTML报告内容异常"
        fi
    else
        log_fail "Python HTML报告生成失败"
    fi
}

# -----------------------------------------------------------------------------
# 测试6: 端到端流程验证
# -----------------------------------------------------------------------------

test_end_to_end() {
    log_section "测试6: 端到端流程验证"

    log_info "验证完整流程..."

    # 检查所有必需文件是否存在
    local all_pass=true

    if [ ! -f "$TEST_OUTPUT_DIR/test_refunds.json" ]; then
        log_fail "端到端流程失败: 模拟数据未生成"
        all_pass=false
    fi

    if [ ! -f "$TEST_OUTPUT_DIR/python_anomalies.json" ]; then
        log_fail "端到端流程失败: Python检测结果未生成"
        all_pass=false
    fi

    if [ ! -f "$REPORTS_DIR/test_integration_report.html" ]; then
        log_fail "端到端流程失败: TypeScript HTML报告未生成"
        all_pass=false
    fi

    if [ ! -f "$REPORTS_DIR/python_test_report.html" ]; then
        log_fail "端到端流程失败: Python HTML报告未生成"
        all_pass=false
    fi

    if $all_pass; then
        log_success "端到端流程验证通过！完整流程正常运行"
    fi
}

# -----------------------------------------------------------------------------
# 测试总结
# -----------------------------------------------------------------------------

print_summary() {
    log_section "测试总结"

    local total=$((PASSED + FAILED))

    echo "" | tee -a "$LOG_FILE"
    echo -e "${BLUE}============================================================================${NC}" | tee -a "$LOG_FILE"
    echo -e "${BLUE}  测试统计${NC}" | tee -a "$LOG_FILE"
    echo -e "${BLUE}============================================================================${NC}" | tee -a "$LOG_FILE"
    echo "" | tee -a "$LOG_FILE"
    echo -e "  ${GREEN}通过: $PASSED${NC}" | tee -a "$LOG_FILE"
    echo -e "  ${RED}失败: $FAILED${NC}" | tee -a "$LOG_FILE"
    echo -e "  总计: $total" | tee -a "$LOG_FILE"
    echo "" | tee -a "$LOG_FILE"

    if [ $FAILED -eq 0 ]; then
        echo -e "${GREEN}  所有测试通过！${NC}" | tee -a "$LOG_FILE"
        echo "" | tee -a "$LOG_FILE"
        return 0
    else
        echo -e "${RED}  部分测试失败，请检查日志: $LOG_FILE${NC}" | tee -a "$LOG_FILE"
        echo "" | tee -a "$LOG_FILE"
        return 1
    fi
}

# -----------------------------------------------------------------------------
# 主函数
# -----------------------------------------------------------------------------

main() {
    echo "" | tee -a "$LOG_FILE"
    echo -e "${YELLOW}============================================================================${NC}" | tee -a "$LOG_FILE"
    echo -e "${YELLOW}         门诊退费异常检测系统 - 集成测试${NC}" | tee -a "$LOG_FILE"
    echo -e "${YELLOW}         测试流程: 生成模拟数据 → Python检测 → TypeScript CLI → HTML报告${NC}" | tee -a "$LOG_FILE"
    echo -e "${YELLOW}============================================================================${NC}" | tee -a "$LOG_FILE"
    echo "" | tee -a "$LOG_FILE"

    # 初始化日志
    echo "集成测试开始 - $(date)" > "$LOG_FILE"

    # 检查必需命令
    check_command python || exit 1
    check_command node || exit 1

    # 准备测试环境
    prepare_test_environment

    # 运行测试
    test_generate_sample_data
    test_python_detection
    test_typescript_cli_analyze
    test_typescript_cli_report
    test_python_html_report
    test_end_to_end

    # 输出总结
    print_summary

    exit $FAILED
}

# 运行主函数
main "$@"