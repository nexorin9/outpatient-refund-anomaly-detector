"""
规则引擎单元测试
测试等额退费、高频退费、退费后立即再缴费、大额退费检测的正确性
"""

import sys
from pathlib import Path

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from rule_engine import (
    detect_equal_refund,
    detect_high_freq_refund,
    detect_refund_then_charge,
    detect_large_refund,
)


def create_refund_record(patient_id, department, timestamp, charge_amount, refund_amount, invoice_id="INV001"):
    """创建退费记录"""
    return {
        "patient_id": patient_id,
        "department": department,
        "timestamp": timestamp,
        "charge_amount": charge_amount,
        "refund_amount": refund_amount,
        "invoice_id": invoice_id,
    }


class TestDetectEqualRefund:
    """测试等额退费检测"""

    def test_no_equal_refund(self):
        """无等额退费时返回空"""
        records = [
            create_refund_record("P001", "内科", "2024-01-01T10:00:00", 100, 50),
            create_refund_record("P001", "内科", "2024-01-02T10:00:00", 100, 60),
        ]
        result = detect_equal_refund(records)
        assert len(result) == 0

    def test_equal_refund_detected(self):
        """检测到等额退费"""
        records = [
            create_refund_record("P001", "内科", "2024-01-01T10:00:00", 100, 50),
            create_refund_record("P001", "内科", "2024-01-02T10:00:00", 100, 50),
        ]
        result = detect_equal_refund(records)
        assert len(result) == 1
        assert result[0]["patient_id"] == "P001"
        assert result[0]["refund_amount"] == 50
        assert result[0]["consecutive_count"] == 2

    def test_multiple_equal_refund_groups(self):
        """多组等额退费"""
        records = [
            create_refund_record("P001", "内科", "2024-01-01T10:00:00", 100, 50),
            create_refund_record("P001", "内科", "2024-01-02T10:00:00", 100, 50),
            create_refund_record("P002", "外科", "2024-01-01T10:00:00", 200, 80),
            create_refund_record("P002", "外科", "2024-01-02T10:00:00", 200, 80),
        ]
        result = detect_equal_refund(records)
        assert len(result) == 2

    def test_different_amounts_not_flagged(self):
        """不同金额不会被标记"""
        records = [
            create_refund_record("P001", "内科", "2024-01-01T10:00:00", 100, 50),
            create_refund_record("P001", "内科", "2024-01-02T10:00:00", 100, 51),  # 略有不同
        ]
        result = detect_equal_refund(records)
        assert len(result) == 0


class TestDetectHighFreqRefund:
    """测试高频退费检测"""

    def test_normal_frequency(self):
        """正常频率不标记"""
        records = [
            create_refund_record("P001", "内科", "2024-01-01T10:00:00", 100, 50),
            create_refund_record("P001", "内科", "2024-01-10T10:00:00", 100, 50),
        ]
        result = detect_high_freq_refund(records)
        assert len(result) == 0

    def test_high_freq_detected(self):
        """检测到高频退费（7天内3次）"""
        records = [
            create_refund_record("P001", "内科", "2024-01-01T10:00:00", 100, 50),
            create_refund_record("P001", "内科", "2024-01-03T10:00:00", 100, 30),
            create_refund_record("P001", "内科", "2024-01-05T10:00:00", 100, 20),
        ]
        result = detect_high_freq_refund(records)
        assert len(result) == 1
        assert result[0]["patient_id"] == "P001"
        assert result[0]["refund_count_7d"] == 3

    def test_different_patients_not_counted(self):
        """不同患者不互相影响"""
        records = [
            create_refund_record("P001", "内科", "2024-01-01T10:00:00", 100, 50),
            create_refund_record("P001", "内科", "2024-01-03T10:00:00", 100, 30),
            create_refund_record("P002", "内科", "2024-01-02T10:00:00", 100, 40),
            create_refund_record("P002", "内科", "2024-01-04T10:00:00", 100, 20),
        ]
        result = detect_high_freq_refund(records)
        # P001 有2次，P002有2次，都不触发阈值3
        assert len(result) == 0


class TestDetectRefundThenCharge:
    """测试退费后立即再缴费检测"""

    def test_no_immediate_charge(self):
        """无立即再缴费"""
        records = [
            create_refund_record("P001", "内科", "2024-01-01T10:00:00", 100, 50),
            create_refund_record("P001", "内科", "2024-01-01T12:00:00", 100, 0),  # 2小时后
        ]
        result = detect_refund_then_charge(records)
        assert len(result) == 0

    def test_immediate_charge_detected(self):
        """检测到退费后立即再缴费（5分钟内）"""
        records = [
            create_refund_record("P001", "内科", "2024-01-01T10:00:00", 100, 50),
            create_refund_record("P001", "内科", "2024-01-01T10:03:00", 100, 0),  # 3分钟后
        ]
        result = detect_refund_then_charge(records)
        assert len(result) == 1
        assert result[0]["patient_id"] == "P001"
        assert result[0]["interval_minutes"] == 3

    def test_different_department_not_flagged(self):
        """不同科室不标记"""
        records = [
            create_refund_record("P001", "内科", "2024-01-01T10:00:00", 100, 50),
            create_refund_record("P001", "外科", "2024-01-01T10:03:00", 100, 0),
        ]
        result = detect_refund_then_charge(records)
        assert len(result) == 0

    def test_over_threshold_not_flagged(self):
        """超过5分钟不标记"""
        records = [
            create_refund_record("P001", "内科", "2024-01-01T10:00:00", 100, 50),
            create_refund_record("P001", "内科", "2024-01-01T10:10:00", 100, 0),  # 10分钟后
        ]
        result = detect_refund_then_charge(records)
        assert len(result) == 0


class TestDetectLargeRefund:
    """测试大额退费检测"""

    def test_normal_refund(self):
        """正常金额不标记"""
        records = [
            create_refund_record("P001", "内科", "2024-01-01T10:00:00", 100, 500),
        ]
        result = detect_large_refund(records)
        assert len(result) == 0

    def test_large_refund_detected(self):
        """检测到大额退费（>=1000）"""
        records = [
            create_refund_record("P001", "内科", "2024-01-01T10:00:00", 100, 1500),
        ]
        result = detect_large_refund(records)
        assert len(result) == 1
        assert result[0]["patient_id"] == "P001"
        assert result[0]["refund_amount"] == 1500

    def test_exact_threshold(self):
        """刚好达到阈值"""
        records = [
            create_refund_record("P001", "内科", "2024-01-01T10:00:00", 100, 1000),
        ]
        result = detect_large_refund(records)
        assert len(result) == 1

    def test_multiple_large_refunds(self):
        """多个大额退费"""
        records = [
            create_refund_record("P001", "内科", "2024-01-01T10:00:00", 100, 1500),
            create_refund_record("P002", "外科", "2024-01-01T10:00:00", 200, 2000),
        ]
        result = detect_large_refund(records)
        assert len(result) == 2


def run_tests():
    """运行所有测试"""
    test_classes = [
        TestDetectEqualRefund,
        TestDetectHighFreqRefund,
        TestDetectRefundThenCharge,
        TestDetectLargeRefund,
    ]

    total = 0
    passed = 0
    failed = []

    for test_class in test_classes:
        print(f"\n{'='*60}")
        print(f"测试类: {test_class.__name__}")
        print('='*60)

        instance = test_class()
        for method_name in dir(instance):
            if method_name.startswith("test_"):
                total += 1
                try:
                    method = getattr(instance, method_name)
                    method()
                    print(f"  ✓ {method_name}")
                    passed += 1
                except AssertionError as e:
                    print(f"  ✗ {method_name}: {e}")
                    failed.append(f"{test_class.__name__}.{method_name}")

    print(f"\n{'='*60}")
    print(f"测试结果: {passed}/{total} 通过")
    print('='*60)

    if failed:
        print(f"\n失败的测试:")
        for f in failed:
            print(f"  - {f}")
        return 1

    return 0


if __name__ == "__main__":
    import sys
    sys.exit(run_tests())