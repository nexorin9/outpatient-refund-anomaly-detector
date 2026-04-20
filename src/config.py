"""
配置参数模块
Configuration parameters for the outpatient refund anomaly detector
"""

import os
from pathlib import Path
from typing import Optional, Dict, Any

try:
    import yaml
except ImportError:
    yaml = None

# 项目根目录
PROJECT_ROOT = Path(__file__).parent.parent

# 数据目录
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "output"

# 确保目录存在
DATA_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

# 票据目录
INVOICE_DIR = DATA_DIR / "invoices"
INVOICE_DIR.mkdir(exist_ok=True)

# 模拟数据文件路径
SAMPLE_DATA_FILE = DATA_DIR / "sample_refunds.json"
ANOMALIES_FILE = OUTPUT_DIR / "anomalies.json"
REPORT_FILE = OUTPUT_DIR / "report.html"

# OCR 配置
OCR_CONFIG = {
    "engine": "paddleocr",  # paddleocr 或 tesseract
    "use_angle_cls": True,
    "lang": "ch",
    "use_gpu": False,
    "det_db_thresh": 0.3,
    "det_db_thresh_bin": 0.5,
    "rec_batch_num": 6,
    "max_time": 10,
}

# Tesseract 配置（降级方案）
TESSERACT_CONFIG = {
    "lang": "chi_sim+eng",
    "config": "--oem 3 --psm 6",
}

# 规则阈值配置
RULE_THRESHOLDS = {
    # 等额退费检测：连续退费次数 >= min_count 定义为异常
    "equal_refund": {
        "min_count": 2,
    },
    # 高频退费检测：7 天内退费次数 >= min_count 定义为异常
    "high_freq_refund": {
        "days": 7,
        "min_count": 3,
    },
    # 退费后立即再缴费检测：时间间隔 <= minutes 定义为异常
    "refund_then_charge": {
        "minutes": 5,
    },
    # 大额退费检测：单笔退费 >= amount 元定义为异常
    "large_refund": {
        "amount": 1000,
    },
    # 异常时间模式检测：非工作时间退费占比 > ratio 定义为异常
    "abnormal_time": {
        "work_start_hour": 6,
        "work_end_hour": 22,
        "ratio_threshold": 0.5,
    },
}

# 模拟数据生成配置
SIMULATOR_CONFIG = {
    "normal_count": 100,
    "anomaly_count": 80,
    "departments": [
        "内科", "外科", "儿科", "妇科", "骨科",
        "眼科", "耳鼻喉科", "皮肤科", "口腔科", "中医科"
    ],
    "patient_id_prefix": "P",
    "invoice_id_prefix": "INV",
}

# 日志配置
LOG_CONFIG = {
    "level": "INFO",
    "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    "file": OUTPUT_DIR / "detector.log",
}

# API 配置
API_CONFIG = {
    "host": "0.0.0.0",
    "port": 3000,
    "api_key": os.getenv("API_KEY", ""),
}

# 可配置项
CONFIGURABLE = {
    "invoice_dir": INVOICE_DIR,
    "output_dir": OUTPUT_DIR,
    "thresholds": RULE_THRESHOLDS,
    "ocr": OCR_CONFIG,
}


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> None:
    """
    深度合并两个字典，override 的值会覆盖 base 中对应的值。
    对于嵌套字典，会递归合并。

    Args:
        base: 基础字典（会被就地修改）
        override: 覆盖字典
    """
    for key, value in override.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value


def load_config_from_yaml(config_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    从 YAML 文件加载配置，覆盖默认配置

    Args:
        config_path: YAML 配置文件路径，默认使用项目根目录的 config.yaml

    Returns:
        加载的配置字典

    Raises:
        ImportError: 当 pyyaml 未安装时
        FileNotFoundError: 当配置文件不存在时
    """
    if yaml is None:
        raise ImportError("pyyaml 未安装，请运行: pip install pyyaml")

    if config_path is None:
        config_path = PROJECT_ROOT / "config.yaml"

    config_path = Path(config_path)
    if not config_path.exists():
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    with open(config_path, "r", encoding="utf-8") as f:
        yaml_config = yaml.safe_load(f)

    # 更新 RULE_THRESHOLDS（深度合并，保持引用一致性）
    if "rule_thresholds" in yaml_config:
        global RULE_THRESHOLDS
        _deep_merge(RULE_THRESHOLDS, yaml_config["rule_thresholds"])

    # 更新 OCR_CONFIG
    if "ocr" in yaml_config:
        global OCR_CONFIG
        OCR_CONFIG.update(yaml_config["ocr"])

    # 更新 SIMULATOR_CONFIG
    if "simulator" in yaml_config:
        global SIMULATOR_CONFIG
        SIMULATOR_CONFIG.update(yaml_config["simulator"])

    return yaml_config


def get_config_source() -> str:
    """
    获取当前配置来源

    Returns:
        配置来源描述字符串
    """
    return "config.py defaults"


def reset_to_defaults() -> None:
    """重置配置到默认值（仅在测试时使用）"""
    global RULE_THRESHOLDS, OCR_CONFIG, SIMULATOR_CONFIG

    default_thresholds = {
        "equal_refund": {"min_count": 2},
        "high_freq_refund": {"days": 7, "min_count": 3},
        "refund_then_charge": {"minutes": 5},
        "large_refund": {"amount": 1000},
        "abnormal_time": {"work_start_hour": 6, "work_end_hour": 22, "ratio_threshold": 0.5},
    }
    _deep_merge(RULE_THRESHOLDS, default_thresholds)
    # Remove keys not in defaults (for keys that were added via YAML)
    for key in list(RULE_THRESHOLDS.keys()):
        if key not in default_thresholds:
            del RULE_THRESHOLDS[key]

    default_ocr = {
        "engine": "paddleocr",
        "use_angle_cls": True,
        "lang": "ch",
        "use_gpu": False,
        "det_db_thresh": 0.3,
        "det_db_thresh_bin": 0.5,
        "rec_batch_num": 6,
        "max_time": 10,
    }
    OCR_CONFIG.clear()
    OCR_CONFIG.update(default_ocr)

    default_simulator = {
        "normal_count": 100,
        "anomaly_count": 80,
        "departments": [
            "内科", "外科", "儿科", "妇科", "骨科",
            "眼科", "耳鼻喉科", "皮肤科", "口腔科", "中医科"
        ],
        "patient_id_prefix": "P",
        "invoice_id_prefix": "INV",
    }
    SIMULATOR_CONFIG.clear()
    SIMULATOR_CONFIG.update(default_simulator)
