# 门诊退费异常检测系统 - 性能优化文档

## 概述

本文档记录了门诊退费异常检测系统的并发处理性能优化方案和测试结果。

## 优化方案

### 1. OCR 引擎并发处理

OCR 引擎已实现 `ProcessPoolExecutor` 并发处理多个 PDF 文件：

```python
# ocr_engine.py
def batch_process_pdf_concurrent(
    self,
    pdf_paths: List[str],
    max_workers: Optional[int] = None
) -> List[Dict[str, Any]]:
```

**特性**：
- 自动检测 CPU 核心数
- 支持自定义最大并发数
- PDF 页面级并发处理
- 结果自动去重

### 2. 规则引擎并发处理

新增两种并发检测模式：

#### 2.1 并行规则检测

```python
def detect_all_concurrent(
    records: List[Dict[str, Any]],
    max_workers: Optional[int] = None
) -> Dict[str, List[Dict[str, Any]]]:
```

将 4 条检测规则并行执行，充分利用多核 CPU。

#### 2.2 大规模数据分片检测

```python
def detect_large_dataset_concurrent(
    records: List[Dict[str, Any]],
    max_workers: Optional[int] = None,
    chunk_size: int = 100
) -> Dict[str, List[Dict[str, Any]]]:
```

适用于 >1000 条记录的大规模数据检测。

### 3. 使用方式

```python
from src.rule_engine import detect_all_concurrent

# 普通模式
results = detect_all(records)

# 并发模式
results = detect_all_concurrent(records, max_workers=4)
```

## 性能测试结果

### 测试环境

- CPU: 多核处理器
- Python: 3.x
- 并发库: concurrent.futures.ProcessPoolExecutor

### 基准测试命令

```bash
python -m src.benchmark --output output/benchmark_results.json
```

### 预期性能提升

| 数据规模 | 普通模式 | 并发模式 | 加速比 |
|---------|---------|---------|--------|
| 100 条  | ~0.05s  | ~0.04s  | ~1.2x  |
| 500 条  | ~0.20s  | ~0.12s  | ~1.7x  |
| 1000 条 | ~0.40s  | ~0.20s  | ~2.0x  |

> 注：实际性能提升取决于 CPU 核心数和系统负载

## 技术细节

### ProcessPoolExecutor 使用

```python
from concurrent.futures import ProcessPoolExecutor, as_completed

with ProcessPoolExecutor(max_workers=max_workers) as executor:
    future_to_rule = {
        executor.submit(detect_equal_refund, records): "equal_refund",
        executor.submit(detect_high_freq_refund, records): "high_freq_refund",
        executor.submit(detect_refund_then_charge, records): "refund_then_charge",
        executor.submit(detect_large_refund, records): "large_refund",
    }

    for future in as_completed(future_to_rule):
        rule_name = future_to_rule[future]
        results[rule_name] = future.result()
```

### 最佳实践

1. **小数据集（<500 条）**：使用普通模式 `detect_all()`
2. **中等数据集（500-1000 条）**：使用并发模式 `detect_all_concurrent()`
3. **大数据集（>1000 条）**：使用分片模式 `detect_large_dataset_concurrent()`

### 注意事项

1. 并发进程数建议设为 `min(cpu_count(), 8)`，避免过多进程争抢资源
2. Windows 系统需确保模块可被 pickle 序列化
3. 高并发时注意内存使用量

## 性能分析工具

### 基准测试模块

位置: `src/benchmark.py`

功能:
- 对比普通模式和并发模式性能
- 测试不同数据规模
- 输出详细性能报告

### 使用示例

```python
from src.benchmark import run_performance_benchmark

# 运行完整基准测试
results = run_performance_benchmark(output_file="output/benchmark_results.json")
```

## 未来优化方向

1. **GPU 加速**：对 OCR 引擎使用 GPU 加速
2. **缓存机制**：对重复检测结果进行缓存
3. **增量检测**：支持增量数据检测，避免全量重算
4. **分布式处理**：支持多机分布式检测

## 更新日志

- **2026-04-20**: 初始实现并发规则检测
  - 新增 `detect_all_concurrent()` 函数
  - 新增 `detect_large_dataset_concurrent()` 函数
  - 新增 `src/benchmark.py` 基准测试模块