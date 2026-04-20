"""
性能基准测试模块
测量并发处理优化前后的性能对比
"""

import json
import logging
import time
import sys
from pathlib import Path
from typing import Dict, Any, List, Optional
from concurrent.futures import ProcessPoolExecutor

# 设置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# 尝试导入项目模块
try:
    from .data_simulator import generate_dataset
    from .rule_engine import detect_all, detect_all_concurrent
    from .anomaly_detector import RefundAnomalyDetector
except ImportError:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from src.data_simulator import generate_dataset
    from src.rule_engine import detect_all, detect_all_concurrent
    from src.anomaly_detector import RefundAnomalyDetector


def benchmark_rule_engine(
    records: List[Dict[str, Any]],
    iterations: int = 3
) -> Dict[str, Any]:
    """
    对比普通模式和并发模式的规则引擎性能

    Args:
        records: 测试数据
        iterations: 迭代次数取平均值

    Returns:
        性能对比结果
    """
    logger.info(f"开始规则引擎性能测试，数据量: {len(records)} 条")

    # 预热
    logger.info("预热...")
    detect_all(records[:min(100, len(records))])
    detect_all_concurrent(records[:min(100, len(records))])

    # 测试普通模式
    logger.info(f"测试普通模式（{iterations} 次迭代）...")
    normal_times = []
    for i in range(iterations):
        start = time.time()
        results = detect_all(records)
        elapsed = time.time() - start
        normal_times.append(elapsed)
        logger.info(f"  第 {i+1} 次: {elapsed:.4f} 秒")

    avg_normal = sum(normal_times) / len(normal_times)
    logger.info(f"普通模式平均耗时: {avg_normal:.4f} 秒")

    # 测试并发模式
    logger.info(f"测试并发模式（{iterations} 次迭代）...")
    concurrent_times = []
    for i in range(iterations):
        start = time.time()
        results = detect_all_concurrent(records)
        elapsed = time.time() - start
        concurrent_times.append(elapsed)
        logger.info(f"  第 {i+1} 次: {elapsed:.4f} 秒")

    avg_concurrent = sum(concurrent_times) / len(concurrent_times)
    logger.info(f"并发模式平均耗时: {avg_concurrent:.4f} 秒")

    # 计算提升
    speedup = avg_normal / avg_concurrent if avg_concurrent > 0 else 1.0
    improvement = ((avg_normal - avg_concurrent) / avg_normal * 100) if avg_normal > 0 else 0

    return {
        "data_size": len(records),
        "iterations": iterations,
        "normal_mode": {
            "avg_time": avg_normal,
            "times": normal_times,
        },
        "concurrent_mode": {
            "avg_time": avg_concurrent,
            "times": concurrent_times,
        },
        "speedup": speedup,
        "improvement_percent": improvement,
    }


def benchmark_anomaly_detector(
    records: List[Dict[str, Any]],
    iterations: int = 3
) -> Dict[str, Any]:
    """
    测试完整检测流程的性能

    Args:
        records: 测试数据
        iterations: 迭代次数

    Returns:
        性能测试结果
    """
    logger.info(f"开始异常检测器性能测试，数据量: {len(records)} 条")

    times = []

    for i in range(iterations):
        logger.info(f"  第 {i+1} 次迭代...")
        detector = RefundAnomalyDetector()
        start = time.time()
        detector.load_data = lambda _: records  # Mock data loading
        detector.records = records
        detector.run_all_rules()
        detector.merge_results()
        elapsed = time.time() - start
        times.append(elapsed)
        logger.info(f"    耗时: {elapsed:.4f} 秒")

    avg_time = sum(times) / len(times)
    logger.info(f"平均耗时: {avg_time:.4f} 秒")

    return {
        "data_size": len(records),
        "iterations": iterations,
        "avg_time": avg_time,
        "times": times,
        "throughput": len(records) / avg_time if avg_time > 0 else 0,
    }


def run_performance_benchmark(
    output_file: Optional[Path] = None
) -> Dict[str, Any]:
    """
    运行完整性能基准测试

    Args:
        output_file: 结果输出文件路径

    Returns:
        基准测试结果
    """
    logger.info("=" * 60)
    logger.info("门诊退费异常检测系统 - 性能基准测试")
    logger.info("=" * 60)

    results = {
        "test_date": time.strftime("%Y-%m-%d %H:%M:%S"),
        "datasets": {},
    }

    # 测试不同规模的数据集
    test_sizes = [100, 500, 1000]

    for size in test_sizes:
        logger.info(f"\n--- 测试数据集: {size} 条记录 ---")

        # 生成测试数据
        logger.info(f"生成 {size} 条测试数据...")
        normal_count = int(size * 0.8)
        anomaly_total = size - normal_count
        # 平均分配到4种异常类型
        anomaly_counts = {
            "equal_refund": anomaly_total // 4,
            "high_freq_refund": anomaly_total // 4,
            "refund_then_charge": anomaly_total // 4,
            "large_refund": anomaly_total - (anomaly_total // 4) * 3,
        }
        test_data = generate_dataset(
            normal_count=normal_count,
            anomaly_counts=anomaly_counts,
        )

        # 规则引擎性能测试
        logger.info(f"\n规则引擎性能测试 ({size} 条):")
        rule_results = benchmark_rule_engine(test_data)
        results["datasets"][f"{size}_rules"] = rule_results

        # 完整检测流程测试
        logger.info(f"\n完整检测流程测试 ({size} 条):")
        detector_results = benchmark_anomaly_detector(test_data)
        results["datasets"][f"{size}_detector"] = detector_results

    # 生成性能报告摘要
    logger.info("\n" + "=" * 60)
    logger.info("性能基准测试结果摘要")
    logger.info("=" * 60)

    for size in test_sizes:
        rule_key = f"{size}_rules"
        if rule_key in results["datasets"]:
            r = results["datasets"][rule_key]
            logger.info(f"\n{size} 条记录:")
            logger.info(f"  普通模式: {r['normal_mode']['avg_time']:.4f} 秒")
            logger.info(f"  并发模式: {r['concurrent_mode']['avg_time']:.4f} 秒")
            logger.info(f"  加速比: {r['speedup']:.2f}x")
            logger.info(f"  性能提升: {r['improvement_percent']:.1f}%")

    # 保存结果
    if output_file:
        output_file = Path(output_file)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        logger.info(f"\n详细结果已保存到: {output_file}")

    return results


def main():
    """命令行入口"""
    import argparse

    parser = argparse.ArgumentParser(description="性能基准测试")
    parser.add_argument(
        "--output", "-o",
        type=Path,
        default=Path("output/benchmark_results.json"),
        help="输出文件路径"
    )
    parser.add_argument(
        "--size", "-s",
        type=int,
        nargs="+",
        default=[100, 500, 1000],
        help="测试数据集大小"
    )

    args = parser.parse_args()

    # 清理已存在的 handlers
    logger.handlers.clear()

    # 重新配置日志
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s"
    )

    results = run_performance_benchmark(args.output)

    print("\n" + "=" * 60)
    print("测试完成!")
    print("=" * 60)

    return 0


if __name__ == "__main__":
    sys.exit(main())