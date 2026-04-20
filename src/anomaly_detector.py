"""
门诊退费异常检测主程序
实现异常检测主逻辑：加载数据，执行4条规则，合并结果并输出
"""

import argparse
import csv
import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional

try:
    from .rule_engine import detect_all
except ImportError:
    from rule_engine import detect_all

try:
    from .config import DATA_DIR, OUTPUT_DIR, SAMPLE_DATA_FILE, LOG_CONFIG, load_config_from_yaml
except ImportError:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import DATA_DIR, OUTPUT_DIR, SAMPLE_DATA_FILE, LOG_CONFIG, load_config_from_yaml

# 必需字段列表
REQUIRED_FIELDS = [
    "patient_id",
    "invoice_id",
    "timestamp",
    "department",
    "charge_amount",
    "refund_amount",
]

# 字段类型映射
FIELD_TYPES = {
    "patient_id": str,
    "invoice_id": str,
    "timestamp": str,
    "department": str,
    "charge_amount": (int, float),
    "refund_amount": (int, float),
    "items": list,
    "record_type": str,
}


def validate_record_schema(record: Dict[str, Any], record_index: int) -> List[str]:
    """
    验证单条记录的数据Schema

    Args:
        record: 待验证的记录
        record_index: 记录索引（用于错误信息）

    Returns:
        错误信息列表，空列表表示验证通过
    """
    errors = []

    # 检查必需字段
    for field in REQUIRED_FIELDS:
        if field not in record:
            errors.append(f"记录 #{record_index}: 缺少必需字段 '{field}'")
        elif record[field] is None:
            errors.append(f"记录 #{record_index}: 字段 '{field}' 不能为 None")
        elif isinstance(record[field], str) and not record[field].strip():
            errors.append(f"记录 #{record_index}: 字段 '{field}' 不能为空字符串")

    # 检查字段类型
    type_errors = []
    for field, expected_type in FIELD_TYPES.items():
        if field in record and record[field] is not None:
            if not isinstance(expected_type, tuple):
                expected_type = (expected_type,)
            if not isinstance(record[field], expected_type):
                actual_type = type(record[field]).__name__
                expected_type_str = " | ".join(t.__name__ for t in expected_type)
                type_errors.append(
                    f"记录 #{record_index}: 字段 '{field}' 类型错误，期望 {expected_type_str}，实际 {actual_type}"
                )
    errors.extend(type_errors)

    # 如果有类型错误，跳过金额合理性检查（避免类型比较错误）
    if type_errors:
        return errors

    # 检查金额合理性
    if "charge_amount" in record and record["charge_amount"] is not None:
        try:
            charge_amount = float(record["charge_amount"])
            if charge_amount < 0:
                errors.append(f"记录 #{record_index}: charge_amount 不能为负数")
            elif charge_amount > 1000000:
                errors.append(f"记录 #{record_index}: charge_amount 超出合理范围 (>{1000000})")
        except (ValueError, TypeError):
            pass  # 类型错误已在上面检查

    if "refund_amount" in record and record["refund_amount"] is not None:
        try:
            refund_amount = float(record["refund_amount"])
            if refund_amount < 0:
                errors.append(f"记录 #{record_index}: refund_amount 不能为负数")
        except (ValueError, TypeError):
            pass  # 类型错误已在上面检查

    # 检查时间格式
    if "timestamp" in record and record["timestamp"] is not None:
        try:
            datetime.fromisoformat(str(record["timestamp"]).replace("/", "-"))
        except (ValueError, TypeError):
            errors.append(
                f"记录 #{record_index}: timestamp 格式错误，无法解析为日期时间: {record['timestamp']}"
            )

    return errors


def validate_dataset_schema(records: List[Dict[str, Any]], verbose: bool = False) -> tuple:
    """
    验证整个数据集的Schema

    Args:
        records: 数据集列表
        verbose: 是否输出详细错误信息

    Returns:
        (是否通过验证, 错误信息列表)
    """
    if not isinstance(records, list):
        return False, ["数据集格式错误：期望 list，实际 " + type(records).__name__]

    if len(records) == 0:
        return False, ["数据集为空"]

    all_errors = []
    max_errors_to_show = 10  # 最多显示10条错误

    for i, record in enumerate(records):
        if not isinstance(record, dict):
            all_errors.append(f"记录 #{i}: 格式错误，期望 dict，实际 {type(record).__name__}")
            continue

        record_errors = validate_record_schema(record, i)
        all_errors.extend(record_errors)

    if all_errors:
        error_summary = [f"数据Schema验证失败，发现 {len(all_errors)} 个错误:"]
        if verbose:
            # 显示详细错误
            for error in all_errors[:max_errors_to_show]:
                error_summary.append(f"  - {error}")
            if len(all_errors) > max_errors_to_show:
                error_summary.append(f"  ... 还有 {len(all_errors) - max_errors_to_show} 个错误（使用 --verbose 查看详情）")
        else:
            # 只显示前几条
            for error in all_errors[:3]:
                error_summary.append(f"  - {error}")
            if len(all_errors) > 3:
                error_summary.append(f"  ... 还有 {len(all_errors) - 3} 个错误")

        return False, error_summary

    return True, []

# 配置日志
def setup_logging(verbose: bool = False, log_file: Optional[Path] = None) -> logging.Logger:
    """
    配置日志系统

    Args:
        verbose: 是否输出详细日志
        log_file: 日志文件路径，None 则只输出到控制台

    Returns:
        配置好的 logger 实例
    """
    logger = logging.getLogger("anomaly_detector")
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)

    # 清除已有 handlers
    logger.handlers.clear()

    # 控制台 handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG if verbose else logging.INFO)
    console_format = logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%H:%M:%S"
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)

    # 文件 handler
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_format = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )
        file_handler.setFormatter(file_format)
        logger.addHandler(file_handler)

    return logger

# 获取 logger 实例
logger = logging.getLogger("anomaly_detector")


class RefundAnomalyDetector:
    """门诊退费异常检测器"""

    def __init__(self, input_file: Optional[Path] = None, quiet: bool = False, verbose: bool = False):
        """
        初始化检测器

        Args:
            input_file: 输入数据文件路径
            quiet: 静默模式，抑制文本输出
            verbose: 详细输出模式
        """
        self.input_file = input_file or SAMPLE_DATA_FILE
        self.records: List[Dict[str, Any]] = []
        self.anomaly_results: Dict[str, List[Dict[str, Any]]] = {}
        self.merged_anomalies: List[Dict[str, Any]] = []
        self.quiet = quiet
        self.verbose = verbose
        self._log = logging.getLogger(f"anomaly_detector.{self.__class__.__name__}")

    def _print(self, *args, **kwargs):
        """打印函数，静默模式下跳过"""
        if not self.quiet:
            print(*args, **kwargs)

    def load_data(self, file_path: Optional[Path] = None) -> List[Dict[str, Any]]:
        """
        从 JSON/CSV 文件加载退费记录

        Args:
            file_path: 数据文件路径，默认使用初始化时的路径

        Returns:
            退费记录列表

        Raises:
            FileNotFoundError: 文件不存在
            ValueError: 文件格式不支持或数据为空
        """
        file_path = file_path or self.input_file

        if not Path(file_path).exists():
            self._log.error(f"数据文件不存在: {file_path}")
            raise FileNotFoundError(f"数据文件不存在: {file_path}")

        suffix = Path(file_path).suffix.lower()

        if suffix == ".json":
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    self.records = json.load(f)
            except json.JSONDecodeError as e:
                self._log.error(f"JSON 解析失败: {e}")
                raise ValueError(f"JSON 解析失败: {e}") from e
        elif suffix == ".csv":
            self.records = []
            try:
                with open(file_path, "r", encoding="utf-8", newline="") as f:
                    reader = csv.DictReader(f)
                    for row_idx, row in enumerate(reader, 1):
                        try:
                            # 转换数值字段类型
                            row["charge_amount"] = float(row.get("charge_amount", 0))
                            row["refund_amount"] = float(row.get("refund_amount", 0))
                            # 解析 items JSON 字段
                            if "items" in row and row["items"]:
                                try:
                                    row["items"] = json.loads(row["items"])
                                except json.JSONDecodeError:
                                    row["items"] = []
                            self.records.append(row)
                        except (ValueError, TypeError) as e:
                            self._log.warning(f"CSV 第 {row_idx} 行解析错误: {e}")
                            if self.verbose:
                                print(f"警告: CSV 第 {row_idx} 行解析错误: {e}", file=sys.stderr)
                            continue
            except Exception as e:
                self._log.error(f"CSV 文件读取失败: {e}")
                raise ValueError(f"CSV 文件读取失败: {e}") from e
        else:
            self._log.error(f"不支持的文件格式: {suffix}，仅支持 .json 和 .csv")
            raise ValueError(f"不支持的文件格式: {suffix}，仅支持 .json 和 .csv")

        # 空数据集检查
        if not self.records:
            self._log.warning("数据集为空")
            self._print("警告: 数据集为空，无数据可处理")
            return self.records

        # Schema 验证
        schema_valid, schema_errors = validate_dataset_schema(self.records, verbose=self.verbose)
        if not schema_valid:
            error_msg = "\n".join(schema_errors)
            self._log.error(f"数据Schema验证失败: {error_msg}")
            print(f"错误: 数据Schema验证失败", file=sys.stderr)
            for err in schema_errors:
                print(f"  {err}", file=sys.stderr)
            raise ValueError("数据Schema验证失败，请检查数据格式")

        self._log.info(f"已加载 {len(self.records)} 条退费记录 from {file_path}")
        self._print(f"已加载 {len(self.records)} 条退费记录")
        return self.records

    def run_all_rules(self, rules: Optional[List[str]] = None) -> Dict[str, List[Dict[str, Any]]]:
        """
        执行所有异常检测规则

        Args:
            rules: 要执行的规则列表，None 表示执行所有规则

        Returns:
            各规则检测结果字典
        """
        if not self.records:
            self._log.warning("数据集为空，跳过异常检测")
            self._print("警告: 数据集为空，无需执行异常检测")
            self.anomaly_results = {}
            return self.anomaly_results

        self._log.info("开始执行异常检测规则")
        all_results = detect_all(self.records)

        if rules is None:
            self.anomaly_results = all_results
        else:
            self.anomaly_results = {
                k: v for k, v in all_results.items() if k in rules
            }
            self._log.info(f"已筛选规则: {', '.join(rules)}")

        # 记录各规则检测结果
        rule_display_names = {
            "equal_refund": "等额退费",
            "high_freq_refund": "高频退费",
            "refund_then_charge": "退费后立即再缴费",
            "large_refund": "大额退费",
            "abnormal_time": "异常时间模式",
        }
        for rule_name, anomalies in self.anomaly_results.items():
            display_name = rule_display_names.get(rule_name, rule_name)
            self._log.info(f"  [{display_name}] 检测到 {len(anomalies)} 条异常")

        # 打印各规则检测结果统计
        self._print("\n异常检测结果统计:")
        self._print("-" * 40)
        for rule_name, anomalies in self.anomaly_results.items():
            display_name = rule_display_names.get(rule_name, rule_name)
            self._print(f"  {display_name}: {len(anomalies)} 条异常")

        total = sum(len(v) for v in self.anomaly_results.values())
        self._log.info(f"异常检测完成: 共检测到 {total} 条异常")

        return self.anomaly_results

    def merge_results(self) -> List[Dict[str, Any]]:
        """
        合并去重所有异常检测结果，生成综合异常报告

        Returns:
            去重后的异常记录列表
        """
        if not self.anomaly_results:
            self._log.warning("无异常检测结果，跳过合并步骤")
            self._print("提示: 无异常检测结果（可能数据集为空或无匹配规则）")
            self.merged_anomalies = []
            return self.merged_anomalies

        self._log.info("开始合并去重异常检测结果")
        seen_patient_refunds = set()
        self.merged_anomalies = []

        for rule_name, anomalies in self.anomaly_results.items():
            for anomaly in anomalies:
                # 创建唯一标识用于去重
                if rule_name == "equal_refund":
                    key = (
                        anomaly["patient_id"],
                        anomaly["department"],
                        "equal_refund",
                        anomaly.get("consecutive_count", 1)
                    )
                elif rule_name == "high_freq_refund":
                    key = (
                        anomaly["patient_id"],
                        "high_freq_refund",
                        anomaly.get("time_range_start", "")
                    )
                elif rule_name == "refund_then_charge":
                    key = (
                        anomaly["patient_id"],
                        anomaly["department"],
                        "refund_then_charge",
                        anomaly.get("refund_time", "")
                    )
                elif rule_name == "large_refund":
                    key = (
                        anomaly["patient_id"],
                        "large_refund",
                        anomaly.get("refund_amount", 0),
                        anomaly.get("timestamp", "")
                    )
                elif rule_name == "abnormal_time":
                    key = (
                        anomaly["patient_id"],
                        "abnormal_time",
                        anomaly.get("non_work_ratio", 0),
                    )
                else:
                    key = (
                        anomaly.get("patient_id", ""),
                        rule_name,
                        str(anomaly)
                    )

                if key not in seen_patient_refunds:
                    seen_patient_refunds.add(key)
                    anomaly["rule"] = rule_name
                    self.merged_anomalies.append(anomaly)

        # 按患者ID和时间排序
        self.merged_anomalies.sort(
            key=lambda x: (x.get("patient_id", ""), x.get("timestamp", ""))
        )

        self._log.info(f"合并去重完成: {len(self.merged_anomalies)} 条异常记录")
        self._print(f"\n合并去重后: 共 {len(self.merged_anomalies)} 条异常记录")
        return self.merged_anomalies

    def to_json(self, output_file: Optional[Path] = None) -> str:
        """
        输出为 JSON 格式

        Args:
            output_file: 输出文件路径，None 则返回字符串

        Returns:
            JSON 字符串或文件路径
        """
        output = {
            "generated_at": datetime.now().isoformat(),
            "total_records": len(self.records),
            "total_anomalies": len(self.merged_anomalies),
            "anomaly_details": self.merged_anomalies,
            "summary": {
                rule: len(details)
                for rule, details in self.anomaly_results.items()
            }
        }

        json_str = json.dumps(output, ensure_ascii=False, indent=2)

        if output_file:
            output_file = Path(output_file)
            output_file.parent.mkdir(parents=True, exist_ok=True)
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(json_str)
            self._print(f"\nJSON 报告已保存到: {output_file}")

        return json_str

    def to_csv(self, output_file: Path) -> None:
        """
        输出为 CSV 格式

        Args:
            output_file: 输出文件路径
        """
        output_file = Path(output_file)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        with open(output_file, "w", encoding="utf-8", newline="") as f:
            if not self.merged_anomalies:
                self._print("无异常记录可导出")
                # 写入表头
                fieldnames = [
                    "patient_id", "rule", "department", "refund_amount",
                    "charge_amount", "timestamp", "invoice_id",
                    "consecutive_count", "refund_count_7d", "interval_minutes",
                    "time_range_start", "time_range_end"
                ]
                writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
                writer.writeheader()
                return

            # 提取所有可能的字段
            fieldnames = [
                "patient_id", "rule", "department", "refund_amount",
                "charge_amount", "timestamp", "invoice_id",
                "consecutive_count", "refund_count_7d", "interval_minutes",
                "time_range_start", "time_range_end"
            ]

            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()

            for anomaly in self.merged_anomalies:
                # 处理嵌套的 records 字段
                if "records" in anomaly:
                    anomaly["records"] = str(anomaly["records"])
                writer.writerow(anomaly)

        self._print(f"CSV 报告已保存到: {output_file}")

    def to_markdown(self, output_file: Optional[Path] = None) -> str:
        """
        输出为 Markdown 格式报告

        Args:
            output_file: 输出文件路径，None 则返回字符串

        Returns:
            Markdown 字符串或文件路径
        """
        # 计算统计信息
        stats = {
            "total": len(self.merged_anomalies),
            "by_type": {},
            "by_department": {},
        }

        for anomaly in self.merged_anomalies:
            rule = anomaly.get("rule", "unknown")
            stats["by_type"][rule] = stats["by_type"].get(rule, 0) + 1
            dept = anomaly.get("department", "未知")
            stats["by_department"][dept] = stats["by_department"].get(dept, 0) + 1

        type_names = {
            "equal_refund": "等额退费",
            "high_freq_refund": "高频退费",
            "refund_then_charge": "退费后立即再缴费",
            "large_refund": "大额退费",
            "abnormal_time": "异常时间模式",
        }

        md = f"""# 门诊退费异常检测报告

生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

## 统计概览

| 指标 | 数值 |
|------|------|
| 总记录数 | {len(self.records)} |
| 异常记录数 | {stats['total']} |
| 异常率 | {len(self.records) and f"{stats['total']/len(self.records)*100:.1f}%" or "0%"} |
| 覆盖科室数 | {len(stats['by_department'])} |

## 异常类型分布

| 异常类型 | 数量 | 占比 |
|----------|------|------|
"""

        for rule, count in stats["by_type"].items():
            type_name = type_names.get(rule, rule)
            pct = stats["total"] and f"{count/stats['total']*100:.1f}%" or "0%"
            md += f"| {type_name} | {count} | {pct} |\n"

        md += """
## 科室异常分布

| 科室 | 异常数量 |
|------|----------|
"""

        for dept, count in sorted(stats["by_department"].items(), key=lambda x: -x[1]):
            md += f"| {dept} | {count} |\n"

        md += """
## 异常记录详情

| 患者ID | 异常类型 | 科室 | 退费金额 | 时间 | 详情 |
|--------|----------|------|----------|------|------|
"""

        for anomaly in self.merged_anomalies:
            rule = anomaly.get("rule", "unknown")
            type_name = type_names.get(rule, rule)
            dept = anomaly.get("department", "未知")
            amount = anomaly.get("refund_amount", anomaly.get("charge_amount", 0))
            timestamp = anomaly.get("timestamp", anomaly.get("refund_time", ""))
            patient_id = anomaly.get("patient_id", "")

            if rule == "high_freq_refund":
                detail = f"7天内{anomaly.get('refund_count_7d', 0)}次退费"
            elif rule == "refund_then_charge":
                detail = f"间隔{anomaly.get('interval_minutes', 0)}分钟"
            elif rule == "equal_refund":
                detail = f"连续{anomaly.get('consecutive_count', 0)}次"
            else:
                detail = "-"

            md += f"| {patient_id} | {type_name} | {dept} | ¥{amount:.2f} | {timestamp} | {detail} |\n"

        md += f"""
---
*门诊退费异常检测系统*
"""

        if output_file:
            output_file = Path(output_file)
            output_file.parent.mkdir(parents=True, exist_ok=True)
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(md)
            self._print(f"Markdown 报告已保存到: {output_file}")

        return md

    def to_excel(self, output_file: Path) -> None:
        """
        输出为 Excel 格式报告

        Args:
            output_file: 输出文件路径
        """
        output_file = Path(output_file)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        try:
            import openpyxl
            from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
            from openpyxl.utils import get_column_letter
        except ImportError:
            self._print("错误: openpyxl 未安装，无法生成 Excel 报告")
            self._print("请运行: pip install openpyxl")
            return

        wb = openpyxl.Workbook()

        # 样式定义
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="3498DB", end_color="3498DB", fill_type="solid")
        header_alignment = Alignment(horizontal="center", vertical="center")
        thin_border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )

        # Sheet 1: 统计概览
        ws_summary = wb.active
        ws_summary.title = "统计概览"

        ws_summary['A1'] = "门诊退费异常检测报告"
        ws_summary['A1'].font = Font(bold=True, size=16)
        ws_summary['A2'] = f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        ws_summary['A2'].font = Font(color="7f8c8d")

        ws_summary['A4'] = "统计指标"
        ws_summary['B4'] = "数值"
        ws_summary['A4'].font = header_font
        ws_summary['B4'].font = header_font
        ws_summary['A4'].fill = header_fill
        ws_summary['B4'].fill = header_fill

        stats_total = len(self.merged_anomalies)
        anomaly_rate = len(self.records) and f"{stats_total/len(self.records)*100:.1f}%" or "0%"

        summary_data = [
            ["总记录数", len(self.records)],
            ["异常记录数", stats_total],
            ["异常率", anomaly_rate],
            ["覆盖科室数", len(set(a.get("department", "未知") for a in self.merged_anomalies))],
        ]

        for i, (label, value) in enumerate(summary_data, start=5):
            ws_summary[f'A{i}'] = label
            ws_summary[f'B{i}'] = value

        ws_summary.column_dimensions['A'].width = 15
        ws_summary.column_dimensions['B'].width = 15

        # Sheet 2: 异常类型分布
        ws_type = wb.create_sheet("异常类型分布")

        ws_type['A1'] = "异常类型"
        ws_type['B1'] = "数量"
        ws_type['C1'] = "占比"
        for cell in ['A1', 'B1', 'C1']:
            ws_type[cell].font = header_font
            ws_type[cell].fill = header_fill
            ws_type[cell].alignment = header_alignment

        type_names = {
            "equal_refund": "等额退费",
            "high_freq_refund": "高频退费",
            "refund_then_charge": "退费后立即再缴费",
            "large_refund": "大额退费",
            "abnormal_time": "异常时间模式",
        }

        stats_by_type = {}
        for anomaly in self.merged_anomalies:
            rule = anomaly.get("rule", "unknown")
            stats_by_type[rule] = stats_by_type.get(rule, 0) + 1

        total_anomalies = len(self.merged_anomalies)
        for i, (rule, count) in enumerate(stats_by_type.items(), start=2):
            type_name = type_names.get(rule, rule)
            pct = total_anomalies and f"{count/total_anomalies*100:.1f}%" or "0%"
            ws_type[f'A{i}'] = type_name
            ws_type[f'B{i}'] = count
            ws_type[f'C{i}'] = pct

        ws_type.column_dimensions['A'].width = 20
        ws_type.column_dimensions['B'].width = 10
        ws_type.column_dimensions['C'].width = 10

        # Sheet 3: 科室分布
        ws_dept = wb.create_sheet("科室分布")

        ws_dept['A1'] = "科室"
        ws_dept['B1'] = "异常数量"
        for cell in ['A1', 'B1']:
            ws_dept[cell].font = header_font
            ws_dept[cell].fill = header_fill
            ws_dept[cell].alignment = header_alignment

        stats_by_dept = {}
        for anomaly in self.merged_anomalies:
            dept = anomaly.get("department", "未知")
            stats_by_dept[dept] = stats_by_dept.get(dept, 0) + 1

        for i, (dept, count) in enumerate(sorted(stats_by_dept.items(), key=lambda x: -x[1]), start=2):
            ws_dept[f'A{i}'] = dept
            ws_dept[f'B{i}'] = count

        ws_dept.column_dimensions['A'].width = 20
        ws_dept.column_dimensions['B'].width = 15

        # Sheet 4: 异常记录详情
        ws_detail = wb.create_sheet("异常记录详情")

        detail_headers = ["患者ID", "异常类型", "科室", "退费金额", "时间", "详情"]
        for col, header in enumerate(detail_headers, start=1):
            cell = ws_detail.cell(row=1, column=col)
            cell.value = header
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment

        for row, anomaly in enumerate(self.merged_anomalies, start=2):
            rule = anomaly.get("rule", "unknown")
            type_name = type_names.get(rule, rule)
            dept = anomaly.get("department", "未知")
            amount = anomaly.get("refund_amount", anomaly.get("charge_amount", 0))
            timestamp = anomaly.get("timestamp", anomaly.get("refund_time", ""))
            patient_id = anomaly.get("patient_id", "")

            if rule == "high_freq_refund":
                detail = f"7天内{anomaly.get('refund_count_7d', 0)}次退费"
            elif rule == "refund_then_charge":
                detail = f"间隔{anomaly.get('interval_minutes', 0)}分钟"
            elif rule == "equal_refund":
                detail = f"连续{anomaly.get('consecutive_count', 0)}次"
            else:
                detail = "-"

            ws_detail.cell(row=row, column=1).value = patient_id
            ws_detail.cell(row=row, column=2).value = type_name
            ws_detail.cell(row=row, column=3).value = dept
            ws_detail.cell(row=row, column=4).value = f"¥{amount:.2f}"
            ws_detail.cell(row=row, column=5).value = timestamp
            ws_detail.cell(row=row, column=6).value = detail

        ws_detail.column_dimensions['A'].width = 15
        ws_detail.column_dimensions['B'].width = 20
        ws_detail.column_dimensions['C'].width = 15
        ws_detail.column_dimensions['D'].width = 12
        ws_detail.column_dimensions['E'].width = 20
        ws_detail.column_dimensions['F'].width = 20

        # 保存文件
        wb.save(output_file)
        self._print(f"Excel 报告已保存到: {output_file}")

    def to_html(self, output_file: Optional[Path] = None) -> str:
        """
        输出为 HTML 格式（含搜索、筛选、患者详情和CSV导出功能）

        Args:
            output_file: 输出文件路径，None 则返回字符串

        Returns:
            HTML 字符串或文件路径
        """
        # 计算统计信息
        stats = {
            "total": len(self.merged_anomalies),
            "by_type": {},
            "by_department": {},
        }

        for anomaly in self.merged_anomalies:
            # 按类型统计
            rule = anomaly.get("rule", "unknown")
            stats["by_type"][rule] = stats["by_type"].get(rule, 0) + 1

            # 按科室统计
            dept = anomaly.get("department", "未知")
            stats["by_department"][dept] = stats["by_department"].get(dept, 0) + 1

        type_names = {
            "equal_refund": "等额退费",
            "high_freq_refund": "高频退费",
            "refund_then_charge": "退费后立即再缴费",
            "large_refund": "大额退费",
            "abnormal_time": "异常时间模式",
        }

        # 生成异常记录JSON数据供JavaScript使用
        import json
        anomalies_json = json.dumps(self.merged_anomalies, ensure_ascii=False, default=str)

        # 生成科室选项HTML
        dept_options = "".join(f'<option value="{dept}">{dept}</option>' for dept in sorted(stats["by_department"].keys()))

        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>门诊退费异常检测报告</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
               background: #f5f7fa; padding: 20px; }}
        .container {{ max-width: 1400px; margin: 0 auto; }}
        h1 {{ color: #2c3e50; margin-bottom: 20px; text-align: center; }}
        .stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin-bottom: 30px; }}
        .stat-card {{ background: white; border-radius: 8px; padding: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        .stat-card h3 {{ color: #7f8c8d; font-size: 14px; margin-bottom: 10px; }}
        .stat-card .value {{ color: #2c3e50; font-size: 32px; font-weight: bold; }}
        .section {{ background: white; border-radius: 8px; padding: 20px; margin-bottom: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        .section h2 {{ color: #2c3e50; margin-bottom: 15px; border-bottom: 2px solid #3498db; padding-bottom: 10px; }}
        table {{ width: 100%; border-collapse: collapse; }}
        th, td {{ padding: 12px; text-align: left; border-bottom: 1px solid #ecf0f1; }}
        th {{ background: #3498db; color: white; font-weight: 600; }}
        tr:hover {{ background: #f8f9fa; }}
        tr.clickable {{ cursor: pointer; }}
        tr.clickable:hover {{ background: #e8f4fc; }}
        .badge {{ display: inline-block; padding: 4px 8px; border-radius: 4px; font-size: 12px; font-weight: 600; }}
        .badge-equal_refund {{ background: #e74c3c; color: white; }}
        .badge-high_freq_refund {{ background: #f39c12; color: white; }}
        .badge-refund_then_charge {{ background: #9b59b6; color: white; }}
        .badge-large_refund {{ background: #e67e22; color: white; }}
        .badge-abnormal_time {{ background: #1abc9c; color: white; }}
        .footer {{ text-align: center; color: #7f8c8d; margin-top: 20px; font-size: 14px; }}
        /* Search and Filter Bar */
        .filter-bar {{ background: white; border-radius: 8px; padding: 15px; margin-bottom: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }}
        .filter-bar input, .filter-bar select {{ padding: 8px 12px; border: 1px solid #ddd; border-radius: 4px; font-size: 14px; }}
        .filter-bar input {{ flex: 1; min-width: 200px; }}
        .filter-bar select {{ min-width: 150px; }}
        .filter-bar button {{ padding: 8px 16px; background: #3498db; color: white; border: none; border-radius: 4px; cursor: pointer; font-size: 14px; }}
        .filter-bar button:hover {{ background: #2980b9; }}
        /* Patient Detail Section */
        .detail-section {{ background: #fff8e1; border: 2px solid #ffc107; border-radius: 8px; padding: 20px; margin-bottom: 20px; display: none; }}
        .detail-section.show {{ display: block; }}
        .detail-header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px; padding-bottom: 10px; border-bottom: 1px solid #ffe082; }}
        .detail-header h3 {{ color: #2c3e50; margin: 0; }}
        .detail-close {{ padding: 5px 15px; background: #6c757d; color: white; border: none; border-radius: 4px; cursor: pointer; }}
        .detail-close:hover {{ background: #5a6268; }}
        .detail-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
        @media (max-width: 768px) {{ .detail-grid {{ grid-template-columns: 1fr; }} }}
        /* Timeline styles */
        .timeline {{ border-left: 3px solid #3498db; padding-left: 25px; margin-left: 5px; }}
        .timeline-item {{ position: relative; padding-bottom: 24px; padding-left: 20px; }}
        .timeline-item::before {{ content: ''; position: absolute; left: -29px; top: 4px; width: 14px; height: 14px; border-radius: 50%; background: #3498db; border: 3px solid #fff; box-shadow: 0 0 0 2px #3498db; }}
        .timeline-item:last-child {{ padding-bottom: 0; }}
        .timeline-date {{ font-size: 12px; color: #7f8c8d; margin-bottom: 4px; }}
        .timeline-content {{ background: #f8f9fa; padding: 12px 16px; border-radius: 6px; border-left: 3px solid #3498db; }}
        .timeline-patient {{ font-weight: 600; color: #2c3e50; margin-bottom: 4px; }}
        .timeline-desc {{ font-size: 13px; color: #5d6d7e; margin: 0; }}
        .text-muted {{ color: #7f8c8d; }}
        /* Print-friendly */
        @media print {{ .filter-bar, .detail-section, tr.clickable:hover {{ display: none !important; }} body {{ padding: 0; }} }}
    </style>
</head>
<body>
    <div class="container">
        <h1>门诊退费异常检测报告</h1>

        <div class="stats">
            <div class="stat-card">
                <h3>总记录数</h3>
                <div class="value">{len(self.records)}</div>
            </div>
            <div class="stat-card">
                <h3>异常记录数</h3>
                <div class="value">{stats['total']}</div>
            </div>
            <div class="stat-card">
                <h3>异常率</h3>
                <div class="value">{len(self.records) and f"{stats['total']/len(self.records)*100:.1f}%" or "0%"}</div>
            </div>
            <div class="stat-card">
                <h3>覆盖科室数</h3>
                <div class="value">{len(stats['by_department'])}</div>
            </div>
        </div>

        <!-- Search and Filter Bar -->
        <div class="filter-bar">
            <input type="text" id="searchInput" placeholder="搜索患者ID、科室..." oninput="applyFilters()">
            <select id="filterType" onchange="applyFilters()">
                <option value="">全部类型</option>
                <option value="equal_refund">等额退费</option>
                <option value="high_freq_refund">高频退费</option>
                <option value="refund_then_charge">退费后立即再缴费</option>
                <option value="large_refund">大额退费</option>
                <option value="abnormal_time">异常时间模式</option>
            </select>
            <select id="filterDept" onchange="applyFilters()">
                <option value="">全部科室</option>
                {dept_options}
            </select>
            <button onclick="exportToCsv()">导出CSV</button>
            <span id="filteredCount" style="margin-left: auto; color: #7f8c8d;">共 {len(self.merged_anomalies)} 条</span>
        </div>

        <!-- Patient Detail Section (hidden by default) -->
        <div class="detail-section" id="detailSection">
            <div class="detail-header">
                <h3>患者详情: <span id="detailPatientId"></span></h3>
                <button class="detail-close" onclick="closeDetail()">关闭</button>
            </div>
            <div class="detail-grid">
                <div>
                    <h4 style="color: #7f8c8d; margin-bottom: 10px;">该患者所有异常记录</h4>
                    <table>
                        <thead>
                            <tr>
                                <th>异常类型</th>
                                <th>科室</th>
                                <th>退费金额</th>
                                <th>时间</th>
                                <th>描述</th>
                            </tr>
                        </thead>
                        <tbody id="detailAnomaliesTable"></tbody>
                    </table>
                </div>
                <div>
                    <h4 style="color: #7f8c8d; margin-bottom: 10px;">异常时间线</h4>
                    <div class="timeline" id="detailTimeline"></div>
                </div>
            </div>
        </div>

        <div class="section">
            <h2>异常类型分布</h2>
            <table>
                <tr>
                    <th>异常类型</th>
                    <th>数量</th>
                    <th>占比</th>
                </tr>
"""

        for rule, count in stats["by_type"].items():
            type_name = type_names.get(rule, rule)
            pct = stats["total"] and f"{count/stats['total']*100:.1f}%" or "0%"
            html += f"""
                <tr>
                    <td><span class="badge badge-{rule}">{type_name}</span></td>
                    <td>{count}</td>
                    <td>{pct}</td>
                </tr>
"""

        html += """
            </table>
        </div>

        <div class="section">
            <h2>科室异常分布</h2>
            <table>
                <tr>
                    <th>科室</th>
                    <th>异常数量</th>
                </tr>
"""

        for dept, count in sorted(stats["by_department"].items(), key=lambda x: -x[1]):
            html += f"""
                <tr>
                    <td>{dept}</td>
                    <td>{count}</td>
                </tr>
"""

        html += """
            </table>
        </div>

        <div class="section">
            <h2>异常记录详情</h2>
            <table id="anomaliesTable">
                <thead>
                    <tr>
                        <th>患者ID</th>
                        <th>异常类型</th>
                        <th>科室</th>
                        <th>退费金额</th>
                        <th>时间</th>
                        <th>详情</th>
                    </tr>
                </thead>
                <tbody id="anomaliesTableBody">
"""

        for anomaly in self.merged_anomalies[:100]:  # 限制显示前100条
            rule = anomaly.get("rule", "unknown")
            type_name = type_names.get(rule, rule)
            dept = anomaly.get("department", "未知")
            amount = anomaly.get("refund_amount", anomaly.get("charge_amount", 0))
            timestamp = anomaly.get("timestamp", anomaly.get("refund_time", ""))
            patient_id = anomaly.get("patient_id", "")

            if rule == "high_freq_refund":
                detail = f"7天内{anomaly.get('refund_count_7d', 0)}次退费"
            elif rule == "refund_then_charge":
                detail = f"间隔{anomaly.get('interval_minutes', 0)}分钟"
            elif rule == "equal_refund":
                detail = f"连续{anomaly.get('consecutive_count', 0)}次"
            else:
                detail = "-"

            html += f"""
                    <tr class="clickable" onclick="showPatientDetail('{patient_id}')">
                        <td>{patient_id}</td>
                        <td><span class="badge badge-{rule}">{type_name}</span></td>
                        <td>{dept}</td>
                        <td>¥{amount:.2f}</td>
                        <td>{timestamp}</td>
                        <td>{detail}</td>
                    </tr>
"""

        html += f"""
                </tbody>
            </table>
            {f'<p style="color:#7f8c8d;margin-top:10px;">显示前 100 条记录，共 {len(self.merged_anomalies)} 条（点击行查看详情）</p>' if len(self.merged_anomalies) > 100 else ''}
        </div>

        <div class="footer">
            <p>生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
            <p>门诊退费异常检测系统</p>
        </div>
    </div>

    <script>
    // All anomalies data
    const allAnomalies = {anomalies_json};

    // Current filtered anomalies
    let filteredAnomalies = allAnomalies;

    // Type labels
    const TYPE_LABELS = {{
        "equal_refund": "等额退费",
        "high_freq_refund": "高频退费",
        "refund_then_charge": "退费后立即再缴费",
        "large_refund": "大额退费",
        "abnormal_time": "异常时间模式"
    }};

    function applyFilters() {{
        const searchText = document.getElementById('searchInput').value.toLowerCase().trim();
        const typeFilter = document.getElementById('filterType').value;
        const deptFilter = document.getElementById('filterDept').value;

        filteredAnomalies = allAnomalies.filter(function(a) {{
            // Search filter
            if (searchText) {{
                var patientMatch = (a.patient_id || '').toLowerCase().includes(searchText);
                var deptMatch = (a.department || '').toLowerCase().includes(searchText);
                var descMatch = (a.rule || '').toLowerCase().includes(searchText);
                if (!patientMatch && !deptMatch && !descMatch) return false;
            }}

            // Type filter
            if (typeFilter && a.rule !== typeFilter) return false;

            // Department filter
            if (deptFilter && a.department !== deptFilter) return false;

            return true;
        }});

        rebuildTable();
        document.getElementById('filteredCount').textContent = '共 ' + filteredAnomalies.length + ' 条';
        closeDetail();
    }}

    function rebuildTable() {{
        var tbody = document.getElementById('anomaliesTableBody');
        var html = '';
        var typeNames = {{
            "equal_refund": "等额退费",
            "high_freq_refund": "高频退费",
            "refund_then_charge": "退费后立即再缴费",
            "large_refund": "大额退费",
            "abnormal_time": "异常时间模式"
        }};

        var maxRows = 100;
        var anomaliesToShow = filteredAnomalies.slice(0, maxRows);

        for (var i = 0; i < anomaliesToShow.length; i++) {{
            var a = anomaliesToShow[i];
            var rule = a.rule || 'unknown';
            var typeName = typeNames[rule] || rule;
            var dept = a.department || '未知';
            var amount = a.refund_amount || a.charge_amount || 0;
            var timestamp = a.timestamp || a.refund_time || '';
            var patient_id = a.patient_id || '';

            var detail = '-';
            if (rule === 'high_freq_refund') {{
                detail = '7天内' + (a.refund_count_7d || 0) + '次退费';
            }} else if (rule === 'refund_then_charge') {{
                detail = '间隔' + (a.interval_minutes || 0) + '分钟';
            }} else if (rule === 'equal_refund') {{
                detail = '连续' + (a.consecutive_count || 0) + '次';
            }}

            html += '<tr class="clickable" onclick="showPatientDetail(\\'' + patient_id + '\\')">' +
                '<td>' + patient_id + '</td>' +
                '<td><span class="badge badge-' + rule + '">' + typeName + '</span></td>' +
                '<td>' + dept + '</td>' +
                '<td>¥' + amount.toFixed(2) + '</td>' +
                '<td>' + timestamp + '</td>' +
                '<td>' + detail + '</td></tr>';
        }}

        tbody.innerHTML = html;
    }}

    function showPatientDetail(patientId) {{
        var patientAnomalies = allAnomalies.filter(function(a) {{ return a.patient_id === patientId; }});

        if (patientAnomalies.length === 0) return;

        // Update header
        document.getElementById('detailPatientId').textContent = patientId;

        // Build anomalies table
        var tbody = document.getElementById('detailAnomaliesTable');
        var html = '';
        var typeNames = {{
            "equal_refund": "等额退费",
            "high_freq_refund": "高频退费",
            "refund_then_charge": "退费后立即再缴费",
            "large_refund": "大额退费",
            "abnormal_time": "异常时间模式"
        }};

        for (var i = 0; i < patientAnomalies.length; i++) {{
            var a = patientAnomalies[i];
            var rule = a.rule || 'unknown';
            var typeName = typeNames[rule] || rule;
            var dept = a.department || '未知';
            var amount = a.refund_amount || a.charge_amount || 0;
            var timestamp = a.timestamp || a.refund_time || '';

            var detail = '-';
            if (rule === 'high_freq_refund') {{
                detail = '7天内' + (a.refund_count_7d || 0) + '次退费';
            }} else if (rule === 'refund_then_charge') {{
                detail = '间隔' + (a.interval_minutes || 0) + '分钟';
            }} else if (rule === 'equal_refund') {{
                detail = '连续' + (a.consecutive_count || 0) + '次';
            }}

            html += '<tr>' +
                '<td><span class="badge badge-' + rule + '">' + typeName + '</span></td>' +
                '<td>' + dept + '</td>' +
                '<td>¥' + amount.toFixed(2) + '</td>' +
                '<td>' + timestamp + '</td>' +
                '<td>' + detail + '</td></tr>';
        }}
        tbody.innerHTML = html;

        // Build timeline
        var timeline = document.getElementById('detailTimeline');
        var sorted = patientAnomalies.filter(function(a) {{ return a.timestamp; }}).sort(function(a, b) {{
            return (a.timestamp || '').localeCompare(b.timestamp || '');
        }});

        if (sorted.length === 0) {{
            timeline.innerHTML = '<p class="text-muted">无可用时间信息</p>';
        }} else {{
            html = '';
            for (var i = 0; i < sorted.length; i++) {{
                var a = sorted[i];
                var rule = a.rule || 'unknown';
                var typeName = typeNames[rule] || rule;
                var dept = a.department || '未知';
                var timestamp = a.timestamp || '-';
                var detail = '-';
                if (rule === 'high_freq_refund') {{
                    detail = '7天内' + (a.refund_count_7d || 0) + '次退费';
                }} else if (rule === 'refund_then_charge') {{
                    detail = '间隔' + (a.interval_minutes || 0) + '分钟';
                }} else if (rule === 'equal_refund') {{
                    detail = '连续' + (a.consecutive_count || 0) + '次';
                }}

                html += '<div class="timeline-item">' +
                    '<div class="timeline-date">' + timestamp + '</div>' +
                    '<div class="timeline-content">' +
                    '<div class="timeline-patient"><span class="badge badge-' + rule + '">' + typeName + '</span></div>' +
                    '<p class="timeline-desc">' + detail + '</p>' +
                    '<small class="text-muted">科室: ' + dept + '</small></div></div>';
            }}
            timeline.innerHTML = html;
        }}

        // Show detail section
        document.getElementById('detailSection').classList.add('show');
        document.getElementById('detailSection').scrollIntoView({{ behavior: 'smooth' }});
    }}

    function closeDetail() {{
        document.getElementById('detailSection').classList.remove('show');
    }}

    function exportToCsv() {{
        var anomalies = filteredAnomalies;
        if (!anomalies || anomalies.length === 0) {{
            alert('无数据可导出');
            return;
        }}

        // CSV headers
        var headers = ['患者ID', '异常类型', '科室', '退费金额', '时间', '描述'];

        // CSV rows
        var typeNames = {{
            "equal_refund": "等额退费",
            "high_freq_refund": "高频退费",
            "refund_then_charge": "退费后立即再缴费",
            "large_refund": "大额退费",
            "abnormal_time": "异常时间模式"
        }};

        var rows = [];
        for (var i = 0; i < anomalies.length; i++) {{
            var a = anomalies[i];
            var rule = a.rule || 'unknown';
            var typeName = typeNames[rule] || rule;
            var dept = a.department || '未知';
            var amount = a.refund_amount || a.charge_amount || 0;
            var timestamp = a.timestamp || a.refund_time || '';

            var detail = '-';
            if (rule === 'high_freq_refund') {{
                detail = '7天内' + (a.refund_count_7d || 0) + '次退费';
            }} else if (rule === 'refund_then_charge') {{
                detail = '间隔' + (a.interval_minutes || 0) + '分钟';
            }} else if (rule === 'equal_refund') {{
                detail = '连续' + (a.consecutive_count || 0) + '次';
            }}

            rows.push([
                a.patient_id || '-',
                typeName,
                dept,
                amount.toFixed(2),
                timestamp,
                detail
            ]);
        }}

        // Build CSV
        var csvContent = '\\ufeff' + headers.join(',') + '\\n';
        for (var i = 0; i < rows.length; i++) {{
            csvContent += rows[i].map(function(cell) {{
                var str = String(cell);
                if (str.includes(',') || str.includes('"') || str.includes('\\n')) {{
                    return '"' + str.replace(/"/g, '""') + '"';
                }}
                return str;
            }}).join(',') + '\\n';
        }}

        // Download
        var blob = new Blob([csvContent], {{ type: 'text/csv;charset=utf-8;' }});
        var url = URL.createObjectURL(blob);
        var link = document.createElement('a');
        link.href = url;
        var date = new Date().toISOString().slice(0, 10);
        link.download = '异常清单_' + date + '.csv';
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        URL.revokeObjectURL(url);
    }}
    </script>
</body>
</html>
"""

        if output_file:
            output_file = Path(output_file)
            output_file.parent.mkdir(parents=True, exist_ok=True)
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(html)
            self._print(f"HTML 报告已保存到: {output_file}")

        return html


def self_check() -> Dict[str, Any]:
    """
    系统自检：检测 OCR 引擎、规则引擎等各模块状态

    Returns:
        包含各模块状态的字典
    """
    import sys
    import subprocess

    result = {
        "status": "healthy",
        "version": "1.0.0",
        "timestamp": datetime.now().isoformat(),
        "modules": {}
    }

    # 1. 检查 Python 环境
    try:
        python_version = sys.version
        result["modules"]["python"] = {
            "status": "healthy",
            "version": python_version,
        }
    except Exception as e:
        result["modules"]["python"] = {
            "status": "error",
            "error": str(e),
        }
        result["status"] = "degraded"

    # 2. 检查规则引擎
    try:
        from .rule_engine import detect_all
        result["modules"]["rule_engine"] = {
            "status": "healthy",
            "rules": ["equal_refund", "high_freq_refund", "refund_then_charge", "large_refund", "abnormal_time"],
        }
    except Exception as e:
        result["modules"]["rule_engine"] = {
            "status": "error",
            "error": str(e),
        }
        result["status"] = "degraded"

    # 3. 检查 OCR 引擎
    try:
        from .ocr_engine import OCREngine, PaddleOCREngine, TesseractOCREngine
        # 尝试检测 PaddleOCR
        paddle_status = "unavailable"
        tesseract_status = "unavailable"

        try:
            import paddle
            paddle_status = "available"
        except ImportError:
            pass

        # 尝试检测 Tesseract
        try:
            result_tesseract = subprocess.run(
                ["tesseract", "--version"],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result_tesseract.returncode == 0:
                tesseract_status = "available"
        except (subprocess.SubprocessError, FileNotFoundError):
            pass

        result["modules"]["ocr_engine"] = {
            "status": "healthy",
            "paddleocr": paddle_status,
            "tesseract": tesseract_status,
        }
    except Exception as e:
        result["modules"]["ocr_engine"] = {
            "status": "error",
            "error": str(e),
        }
        result["status"] = "degraded"

    # 4. 检查配置模块
    try:
        from .config import RULE_THRESHOLDS, OCR_CONFIG
        result["modules"]["config"] = {
            "status": "healthy",
            "rules_loaded": list(RULE_THRESHOLDS.keys()),
        }
    except Exception as e:
        result["modules"]["config"] = {
            "status": "error",
            "error": str(e),
        }
        result["status"] = "degraded"

    # 5. 检查数据目录
    try:
        data_dir = DATA_DIR
        output_dir = OUTPUT_DIR
        result["modules"]["directories"] = {
            "status": "healthy",
            "data_dir_exists": data_dir.exists(),
            "output_dir_exists": output_dir.exists(),
        }
    except Exception as e:
        result["modules"]["directories"] = {
            "status": "error",
            "error": str(e),
        }
        result["status"] = "degraded"

    return result


def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(
        description="门诊退费异常检测工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python -m src.anomaly_detector --input data/sample_refunds.json
  python -m src.anomaly_detector --input data/sample_refunds.json --output report.html --format html
  python -m src.anomaly_detector -i data/sample_refunds.json -o anomalies.json --rules equal_refund large_refund
  python -m src.anomaly_detector --input data/sample_refunds.json --config config.yaml
  python -m src.anomaly_detector --selfcheck
        """
    )

    parser.add_argument(
        "--input", "-i",
        type=Path,
        default=SAMPLE_DATA_FILE,
        help="输入数据文件路径 (JSON/CSV)"
    )
    parser.add_argument(
        "--output", "-o",
        type=Path,
        default=None,
        help="输出文件路径"
    )
    parser.add_argument(
        "--format", "-f",
        choices=["json", "csv", "html", "md", "xlsx"],
        default="json",
        help="输出格式 (默认: json)"
    )
    parser.add_argument(
        "--rules", "-r",
        nargs="+",
        choices=["equal_refund", "high_freq_refund", "refund_then_charge", "large_refund", "abnormal_time"],
        default=None,
        help="指定要执行的检测规则"
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="显示详细输出"
    )
    parser.add_argument(
        "--quiet", "-q",
        action="store_true",
        help="静默模式，抑制文本输出（用于 API 调用）"
    )
    parser.add_argument(
        "--config", "-c",
        type=Path,
        default=None,
        help="指定 YAML 配置文件路径（覆盖默认阈值配置）"
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=None,
        help="日志文件路径（默认: output/detector.log）"
    )
    parser.add_argument(
        "--selfcheck",
        action="store_true",
        help="系统自检：检测各模块状态"
    )

    args = parser.parse_args()

    # 处理 --selfcheck 参数
    if args.selfcheck:
        result = self_check()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(0)

    # 确定日志文件路径
    log_file = args.log_file or (OUTPUT_DIR / "detector.log")

    # 设置日志系统
    setup_logging(verbose=args.verbose, log_file=log_file)
    main_logger = logging.getLogger("anomaly_detector")
    main_logger.info("=" * 50)
    main_logger.info("门诊退费异常检测系统启动")
    main_logger.info("=" * 50)

    try:
        # 加载自定义配置文件（如果指定）
        if args.config:
            if not args.config.exists():
                main_logger.error(f"配置文件不存在: {args.config}")
                print(f"错误: 配置文件不存在: {args.config}", file=sys.stderr)
                sys.exit(1)
            main_logger.info(f"加载配置文件: {args.config}")
            print(f"加载配置文件: {args.config}")
            load_config_from_yaml(args.config)

        # 初始化检测器
        detector = RefundAnomalyDetector(input_file=args.input, quiet=args.quiet, verbose=args.verbose)

        # 加载数据
        detector.load_data(args.input)

        # 执行检测
        detector.run_all_rules(rules=args.rules)

        # 合并结果
        detector.merge_results()

        # 输出结果
        if args.format == "json":
            output_str = detector.to_json(args.output)
            if not args.output:
                print(output_str)
            elif not args.quiet:
                print(f"\nJSON 报告已保存到: {args.output}")
        elif args.format == "csv":
            if not args.output:
                args.output = OUTPUT_DIR / "anomalies.csv"
            detector.to_csv(args.output)
        elif args.format == "html":
            # 即使没有异常也生成报告（显示空状态）
            output_str = detector.to_html(args.output)
            if not args.output:
                print(output_str)
            elif not args.quiet:
                print(f"\nHTML 报告已保存到: {args.output}")
        elif args.format == "md":
            output_str = detector.to_markdown(args.output)
            if not args.output:
                print(output_str)
            elif not args.quiet:
                print(f"\nMarkdown 报告已保存到: {args.output}")
        elif args.format == "xlsx":
            if not args.output:
                args.output = OUTPUT_DIR / "anomalies.xlsx"
            detector.to_excel(args.output)

        # 显示日志摘要
        if not args.quiet:
            print("\n" + "-" * 40)
            print("日志摘要:")
            print(f"  日志文件: {log_file}")
            if args.verbose:
                print("  日志级别: DEBUG")
            else:
                print("  日志级别: INFO")
            print("-" * 40)

        main_logger.info("检测完成")
        if not args.quiet:
            print("\n检测完成!")

    except FileNotFoundError as e:
        main_logger.error(f"文件未找到: {e}")
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)
    except ValueError as e:
        main_logger.error(f"参数错误: {e}")
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        main_logger.error(f"未知错误: {e}", exc_info=True)
        print(f"未知错误: {e}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()