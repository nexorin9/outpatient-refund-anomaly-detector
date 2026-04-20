#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
门诊退费异常检测系统 - CLI 入口

支持通过 python -m src.anomaly_detector 或 python -m src 运行

示例:
    python -m src.anomaly_detector --input data/sample_refunds.json
    python -m src --input data/sample_refunds.json --output report.html --format html
"""

from .anomaly_detector import main

if __name__ == "__main__":
    main()
