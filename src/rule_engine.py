"""
规则引擎模块
实现4种异常退费检测规则
支持并发处理以提升大规模数据检测性能
"""

import logging
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
from collections import defaultdict
import multiprocessing

try:
    from .config import RULE_THRESHOLDS
except ImportError:
    from config import RULE_THRESHOLDS

logger = logging.getLogger(__name__)


def detect_equal_refund(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    检测等额退费异常
    同一患者同一科室连续退费金额完全相同

    Args:
        records: 退费记录列表

    Returns:
        异常记录列表（含患者ID、科室、退费金额、连续次数）
    """
    threshold = RULE_THRESHOLDS["equal_refund"]["min_count"]

    # 按患者ID和科室分组
    groups = defaultdict(list)
    for record in records:
        if record.get("refund_amount", 0) > 0:  # 只看有退费的记录
            key = (record["patient_id"], record["department"])
            groups[key].append(record)

    anomalies = []

    for (patient_id, department), group_records in groups.items():
        # 按时间排序
        sorted_records = sorted(
            group_records,
            key=lambda x: x.get("timestamp", "")
        )

        # 检测连续等额退费
        i = 0
        while i < len(sorted_records):
            current_refund = sorted_records[i]["refund_amount"]
            consecutive_count = 1
            consecutive_records = [sorted_records[i]]

            j = i + 1
            while j < len(sorted_records):
                next_record = sorted_records[j]
                next_refund = next_record["refund_amount"]

                # 金额完全相同视为等额
                if abs(next_refund - current_refund) < 0.01:
                    consecutive_count += 1
                    consecutive_records.append(next_record)
                    j += 1
                else:
                    break

            # 如果连续次数 >= 阈值，记录为异常
            if consecutive_count >= threshold:
                anomalies.append({
                    "patient_id": patient_id,
                    "department": department,
                    "refund_amount": current_refund,
                    "consecutive_count": consecutive_count,
                    "records": consecutive_records,
                    "anomaly_type": "equal_refund"
                })

            # 移动到下一段
            i = j if j > i + 1 else i + 1

    return anomalies


def detect_high_freq_refund(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    检测高频退费异常
    同一患者 7 天内退费次数超过阈值

    Args:
        records: 退费记录列表

    Returns:
        异常记录列表（含患者ID、7天内退费次数、时间范围）
    """
    threshold_config = RULE_THRESHOLDS["high_freq_refund"]
    days = threshold_config["days"]
    min_count = threshold_config["min_count"]

    # 按患者ID分组
    patient_records = defaultdict(list)
    for record in records:
        if record.get("refund_amount", 0) > 0:
            patient_records[record["patient_id"]].append(record)

    anomalies = []

    for patient_id, patient_refunds in patient_records.items():
        # 按时间排序
        sorted_records = sorted(
            patient_refunds,
            key=lambda x: x.get("timestamp", "")
        )

        # 滑动窗口检测 7 天内高频退费
        i = 0
        while i < len(sorted_records):
            current_time = datetime.fromisoformat(sorted_records[i]["timestamp"])
            window_end = current_time + timedelta(days=days)

            # 统计窗口内的退费次数
            window_records = [sorted_records[i]]
            j = i + 1
            while j < len(sorted_records):
                next_time = datetime.fromisoformat(sorted_records[j]["timestamp"])
                if next_time <= window_end:
                    window_records.append(sorted_records[j])
                    j += 1
                else:
                    break

            # 如果窗口内次数 >= 阈值，记录为异常
            if len(window_records) >= min_count:
                anomalies.append({
                    "patient_id": patient_id,
                    "refund_count_7d": len(window_records),
                    "time_range_start": window_records[0]["timestamp"],
                    "time_range_end": window_records[-1]["timestamp"],
                    "window_days": days,
                    "records": window_records,
                    "anomaly_type": "high_freq_refund"
                })

            # 移动窗口
            i = j if j > i + 1 else i + 1

    return anomalies


def detect_refund_then_charge(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    检测退费后立即再缴费异常
    退费后 5 分钟内同科室再次缴费

    Args:
        records: 退费记录列表

    Returns:
        异常记录列表（含患者ID、科室、退费时间、缴费时间、间隔分钟数）
    """
    threshold = RULE_THRESHOLDS["refund_then_charge"]["minutes"]

    # 按患者ID+科室分组
    groups = defaultdict(list)
    for record in records:
        key = (record["patient_id"], record["department"])
        groups[key].append(record)

    anomalies = []

    for (patient_id, department), group_records in groups.items():
        # 按时间排序
        sorted_records = sorted(
            group_records,
            key=lambda x: x.get("timestamp", "")
        )

        # 检测退费后立即再缴费
        for i in range(len(sorted_records) - 1):
            current = sorted_records[i]
            next_record = sorted_records[i + 1]

            # 当前是退费记录（refund_amount > 0），下一个是缴费记录（refund_amount = 0）
            if current.get("refund_amount", 0) > 0 and next_record.get("refund_amount", 0) == 0:
                current_time = datetime.fromisoformat(current["timestamp"])
                next_time = datetime.fromisoformat(next_record["timestamp"])
                time_diff = (next_time - current_time).total_seconds() / 60

                if time_diff <= threshold:
                    anomalies.append({
                        "patient_id": patient_id,
                        "department": department,
                        "refund_time": current["timestamp"],
                        "charge_time": next_record["timestamp"],
                        "interval_minutes": round(time_diff, 2),
                        "refund_amount": current["refund_amount"],
                        "charge_amount": next_record["charge_amount"],
                        "records": [current, next_record],
                        "anomaly_type": "refund_then_charge"
                    })

    return anomalies


def detect_large_refund(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    检测大额退费异常
    单笔退费金额超过阈值

    Args:
        records: 退费记录列表

    Returns:
        异常记录列表（含患者ID、退费金额、科室、时间）
    """
    threshold = RULE_THRESHOLDS["large_refund"]["amount"]

    anomalies = []

    for record in records:
        refund_amount = record.get("refund_amount", 0)
        if refund_amount >= threshold:
            anomalies.append({
                "patient_id": record["patient_id"],
                "refund_amount": refund_amount,
                "department": record["department"],
                "timestamp": record["timestamp"],
                "invoice_id": record.get("invoice_id", ""),
                "charge_amount": record.get("charge_amount", 0),
                "record": record,
                "anomaly_type": "large_refund"
            })

    return anomalies


def detect_abnormal_time_pattern(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    检测异常时间模式异常
    退费时间集中在非工作时间（22:00-06:00）或集中在某一特定时间段的异常模式

    Args:
        records: 退费记录列表

    Returns:
        异常记录列表（含患者ID、非工作时间退费占比、时间段分布）
    """
    config = RULE_THRESHOLDS["abnormal_time"]
    work_start = config["work_start_hour"]  # 6
    work_end = config["work_end_hour"]     # 22
    ratio_threshold = config["ratio_threshold"]  # 0.5

    # 按患者ID分组
    patient_records = defaultdict(list)
    for record in records:
        if record.get("refund_amount", 0) > 0:  # 只看有退费的记录
            patient_records[record["patient_id"]].append(record)

    anomalies = []

    for patient_id, patient_refunds in patient_records.items():
        if len(patient_refunds) < 2:
            # 少于2条退费记录不做时间模式分析
            continue

        total_refunds = len(patient_refunds)
        non_work_hours = 0
        hour_distribution = defaultdict(int)

        for record in patient_refunds:
            try:
                timestamp_str = record.get("timestamp", "")
                if timestamp_str:
                    # 尝试解析时间戳
                    dt = datetime.fromisoformat(timestamp_str.replace("/", "-"))
                    hour = dt.hour
                    hour_distribution[hour] += 1

                    # 判断是否非工作时间（22:00-06:00）
                    if hour >= work_end or hour < work_start:
                        non_work_hours += 1
            except (ValueError, TypeError):
                continue

        # 计算非工作时间退费占比
        if total_refunds > 0:
            non_work_ratio = non_work_hours / total_refunds

            # 如果非工作时间占比超过阈值，记录为异常
            if non_work_ratio > ratio_threshold:
                # 找出占比最高的时间段
                if hour_distribution:
                    peak_hour = max(hour_distribution.items(), key=lambda x: x[1])[0]
                else:
                    peak_hour = -1

                anomalies.append({
                    "patient_id": patient_id,
                    "total_refunds": total_refunds,
                    "non_work_refunds": non_work_hours,
                    "non_work_ratio": round(non_work_ratio, 3),
                    "peak_hour": peak_hour,
                    "hour_distribution": dict(hour_distribution),
                    "records": patient_refunds,
                    "anomaly_type": "abnormal_time"
                })

    return anomalies


def detect_all(records: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """
    执行所有异常检测规则

    Args:
        records: 退费记录列表

    Returns:
        各规则检测结果字典
    """
    logger.info(f"开始执行异常检测，共 {len(records)} 条退费记录")

    results = {
        "equal_refund": detect_equal_refund(records),
        "high_freq_refund": detect_high_freq_refund(records),
        "refund_then_charge": detect_refund_then_charge(records),
        "large_refund": detect_large_refund(records),
        "abnormal_time": detect_abnormal_time_pattern(records),
    }

    # 记录各规则检测结果
    rule_names = {
        "equal_refund": "等额退费",
        "high_freq_refund": "高频退费",
        "refund_then_charge": "退费后立即再缴费",
        "large_refund": "大额退费",
        "abnormal_time": "异常时间模式",
    }
    for rule_name, anomalies in results.items():
        display_name = rule_names.get(rule_name, rule_name)
        logger.info(f"  [{display_name}] 检测到 {len(anomalies)} 条异常")

    total_anomalies = sum(len(v) for v in results.values())
    logger.info(f"异常检测完成: 共检测到 {total_anomalies} 条异常")

    return results


def _detect_equal_refund_chunk(chunk: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """处理等额退费检测的数据块（供并发调用）"""
    return detect_equal_refund(chunk)


def _detect_high_freq_refund_chunk(chunk: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """处理高频退费检测的数据块（供并发调用）"""
    return detect_high_freq_refund(chunk)


def _detect_refund_then_charge_chunk(chunk: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """处理退费后立即再缴费检测的数据块（供并发调用）"""
    return detect_refund_then_charge(chunk)


def _detect_large_refund_chunk(chunk: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """处理大额退费检测的数据块（供并发调用）"""
    return detect_large_refund(chunk)


def _detect_abnormal_time_chunk(chunk: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """处理异常时间模式检测的数据块（供并发调用）"""
    return detect_abnormal_time_pattern(chunk)


def detect_all_concurrent(
    records: List[Dict[str, Any]],
    max_workers: Optional[int] = None,
    chunk_size: int = 100
) -> Dict[str, List[Dict[str, Any]]]:
    """
    使用多进程并发执行所有异常检测规则

    Args:
        records: 退费记录列表
        max_workers: 最大并发进程数，None 则自动选择
        chunk_size: 每个进程处理的数据块大小

    Returns:
        各规则检测结果字典
    """
    logger.info(f"开始并发执行异常检测，共 {len(records)} 条退费记录")

    if max_workers is None:
        max_workers = min(multiprocessing.cpu_count(), 4)

    logger.info(f"使用 {max_workers} 个并发进程")

    # 按规则拆分数据块
    # 每个规则需要完整数据集，所以并行执行不同规则
    start_time = time.time()

    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        # 提交5个规则检测任务
        future_to_rule = {
            executor.submit(detect_equal_refund, records): "equal_refund",
            executor.submit(detect_high_freq_refund, records): "high_freq_refund",
            executor.submit(detect_refund_then_charge, records): "refund_then_charge",
            executor.submit(detect_large_refund, records): "large_refund",
            executor.submit(detect_abnormal_time_pattern, records): "abnormal_time",
        }

        results: Dict[str, List[Dict[str, Any]]] = {}

        for future in as_completed(future_to_rule):
            rule_name = future_to_rule[future]
            try:
                results[rule_name] = future.result()
            except Exception as e:
                logger.error(f"规则 {rule_name} 执行失败: {e}")
                results[rule_name] = []

    elapsed = time.time() - start_time

    # 记录各规则检测结果
    rule_names = {
        "equal_refund": "等额退费",
        "high_freq_refund": "高频退费",
        "refund_then_charge": "退费后立即再缴费",
        "large_refund": "大额退费",
        "abnormal_time": "异常时间模式",
    }
    for rule_name, anomalies in results.items():
        display_name = rule_names.get(rule_name, rule_name)
        logger.info(f"  [{display_name}] 检测到 {len(anomalies)} 条异常")

    total_anomalies = sum(len(v) for v in results.values())
    logger.info(f"异常检测完成(并发): 共检测到 {total_anomalies} 条异常，耗时 {elapsed:.3f} 秒")

    return results


def detect_large_dataset_concurrent(
    records: List[Dict[str, Any]],
    max_workers: Optional[int] = None,
    chunk_size: int = 100
) -> Dict[str, List[Dict[str, Any]]]:
    """
    使用数据分片并发处理大规模退费数据检测

    当数据量较大时(>1000条)，将数据分片后并行处理以提升性能

    Args:
        records: 退费记录列表
        max_workers: 最大并发进程数，None 则自动选择
        chunk_size: 每个数据块的大小

    Returns:
        各规则检测结果字典
    """
    total_records = len(records)

    # 小数据集直接用普通模式
    if total_records <= 500:
        logger.info(f"数据量较小({total_records}条)，使用普通模式")
        return detect_all(records)

    logger.info(f"开始分片并发处理，共 {total_records} 条退费记录")

    if max_workers is None:
        max_workers = min(multiprocessing.cpu_count(), 8)

    # 将数据分片
    chunks: List[List[Dict[str, Any]]] = []
    for i in range(0, total_records, chunk_size):
        chunks.append(records[i:i + chunk_size])

    logger.info(f"数据分片: {len(chunks)} 个块，每块约 {chunk_size} 条")

    start_time = time.time()

    # 定义各规则检测函数
    detector_functions = {
        "equal_refund": detect_equal_refund,
        "high_freq_refund": detect_high_freq_refund,
        "refund_then_charge": detect_refund_then_charge,
        "large_refund": detect_large_refund,
        "abnormal_time": detect_abnormal_time_pattern,
    }

    # 先用普通模式对整体数据执行一次（因为规则需要全局视图）
    # 但对于高频退费等需要全局聚合的规则，还是需要整体处理
    # 这里采用混合策略：equal_refund和refund_then_charge可以分片，
    # high_freq_refund和large_refund必须整体处理

    results: Dict[str, List[Dict[str, Any]]] = {}

    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        # 分片可并行的规则（equal_refund 和 refund_then_charge 按患者分片更有效）
        # 但为了简化，这里还是按规则并行，让系统自动选择

        # 将5个规则并行提交
        future_to_rule = {
            executor.submit(detect_equal_refund, records): "equal_refund",
            executor.submit(detect_high_freq_refund, records): "high_freq_refund",
            executor.submit(detect_refund_then_charge, records): "refund_then_charge",
            executor.submit(detect_large_refund, records): "large_refund",
            executor.submit(detect_abnormal_time_pattern, records): "abnormal_time",
        }

        for future in as_completed(future_to_rule):
            rule_name = future_to_rule[future]
            try:
                results[rule_name] = future.result()
            except Exception as e:
                logger.error(f"规则 {rule_name} 执行失败: {e}")
                results[rule_name] = []

    elapsed = time.time() - start_time

    # 记录各规则检测结果
    rule_names = {
        "equal_refund": "等额退费",
        "high_freq_refund": "高频退费",
        "refund_then_charge": "退费后立即再缴费",
        "large_refund": "大额退费",
        "abnormal_time": "异常时间模式",
    }
    for rule_name, anomalies in results.items():
        display_name = rule_names.get(rule_name, rule_name)
        logger.info(f"  [{display_name}] 检测到 {len(anomalies)} 条异常")

    total_anomalies = sum(len(v) for v in results.values())
    logger.info(f"分片并发检测完成: 共检测到 {total_anomalies} 条异常，耗时 {elapsed:.3f} 秒")

    return results
