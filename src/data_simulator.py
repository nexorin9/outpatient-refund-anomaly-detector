"""
模拟票据数据生成器
生成门诊退费票据模拟数据，包含正常记录和异常记录
"""

import json
import random
import argparse
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from pathlib import Path

# 导入配置
try:
    from .config import SIMULATOR_CONFIG, DATA_DIR
except ImportError:
    from config import SIMULATOR_CONFIG, DATA_DIR


class RefundRecord:
    """退费记录数据模型"""

    def __init__(
        self,
        patient_id: str,
        invoice_id: str,
        timestamp: str,
        department: str,
        charge_amount: float,
        refund_amount: float,
        items: List[Dict[str, Any]],
        record_type: str = "normal",
    ):
        self.patient_id = patient_id
        self.invoice_id = invoice_id
        self.timestamp = timestamp
        self.department = department
        self.charge_amount = charge_amount
        self.refund_amount = refund_amount
        self.items = items
        self.record_type = record_type

    def to_dict(self) -> Dict[str, Any]:
        return {
            "patient_id": self.patient_id,
            "invoice_id": self.invoice_id,
            "timestamp": self.timestamp,
            "department": self.department,
            "charge_amount": self.charge_amount,
            "refund_amount": self.refund_amount,
            "items": self.items,
            "record_type": self.record_type,
        }


def generate_items(department: str, amount: float) -> List[Dict[str, Any]]:
    """生成检查/药品项目列表"""
    item_templates = {
        "内科": ["挂号费", "诊查费", "检查费", "化验费", "药品费"],
        "外科": ["挂号费", "手术费", "检查费", "化验费", "材料费"],
        "儿科": ["挂号费", "诊查费", "检查费", "化验费", "药品费"],
        "妇科": ["挂号费", "诊查费", "检查费", "化验费", "治疗费"],
        "骨科": ["挂号费", "诊查费", "检查费", "化验费", "材料费"],
        "眼科": ["挂号费", "诊查费", "检查费", "治疗费", "手术费"],
        "耳鼻喉科": ["挂号费", "诊查费", "检查费", "治疗费", "药品费"],
        "皮肤科": ["挂号费", "诊查费", "检查费", "治疗费", "药品费"],
        "口腔科": ["挂号费", "诊查费", "检查费", "治疗费", "材料费"],
        "中医科": ["挂号费", "诊查费", "检查费", "中药费", "针灸费"],
    }

    templates = item_templates.get(department, item_templates["内科"])
    items = []
    remaining = amount
    for i, template in enumerate(templates):
        if i == len(templates) - 1:
            item_amount = remaining
        else:
            item_amount = round(random.uniform(10, remaining * 0.5), 2)
            remaining -= item_amount
        items.append({
            "name": template,
            "amount": item_amount
        })

    return items


def generate_normal_record(
    base_time: datetime,
    patient_counter: int,
    invoice_counter: int,
) -> RefundRecord:
    """生成正常退费记录"""
    config = SIMULATOR_CONFIG
    patient_id = f"{config['patient_id_prefix']}{str(patient_counter).zfill(6)}"
    invoice_id = f"{config['invoice_id_prefix']}{str(invoice_counter).zfill(10)}"

    department = random.choice(config["departments"])
    charge_amount = round(random.uniform(50, 2000), 2)
    # 正常退费金额小于缴费金额的 80%
    refund_amount = round(charge_amount * random.uniform(0.3, 0.8), 2)

    items = generate_items(department, charge_amount)

    timestamp = base_time + timedelta(
        hours=random.randint(8, 17),
        minutes=random.randint(0, 59),
        seconds=random.randint(0, 59)
    )

    return RefundRecord(
        patient_id=patient_id,
        invoice_id=invoice_id,
        timestamp=timestamp.isoformat(),
        department=department,
        charge_amount=charge_amount,
        refund_amount=refund_amount,
        items=items,
        record_type="normal"
    )


def generate_equal_refund_records(
    base_time: datetime,
    patient_counter: int,
    invoice_counter: int,
    count: int = 2,
) -> List[RefundRecord]:
    """生成等额退费异常记录（同一患者同一科室连续等额退费）"""
    config = SIMULATOR_CONFIG
    patient_id = f"{config['patient_id_prefix']}{str(patient_counter).zfill(6)}"
    department = random.choice(config["departments"])

    records = []
    base_charge = round(random.uniform(200, 1000), 2)
    base_time += timedelta(hours=random.randint(9, 16))

    for i in range(count):
        invoice_id = f"{config['invoice_id_prefix']}{str(invoice_counter + i).zfill(10)}"
        refund_amount = base_charge  # 完全相同的退费金额

        items = generate_items(department, base_charge)
        timestamp = base_time + timedelta(days=i * random.randint(1, 3))

        record = RefundRecord(
            patient_id=patient_id,
            invoice_id=invoice_id,
            timestamp=timestamp.isoformat(),
            department=department,
            charge_amount=base_charge,
            refund_amount=refund_amount,
            items=items,
            record_type="equal_refund"
        )
        records.append(record)

    return records


def generate_high_freq_refund_records(
    base_time: datetime,
    patient_counter: int,
    invoice_counter: int,
    count: int = 4,
) -> List[RefundRecord]:
    """生成高频退费异常记录（同一患者 7 天内多次退费）"""
    config = SIMULATOR_CONFIG
    patient_id = f"{config['patient_id_prefix']}{str(patient_counter).zfill(6)}"

    records = []
    start_hour = random.randint(9, 14)

    for i in range(count):
        invoice_id = f"{config['invoice_id_prefix']}{str(invoice_counter + i).zfill(10)}"
        department = random.choice(config["departments"])
        charge_amount = round(random.uniform(100, 800), 2)
        refund_amount = round(charge_amount * random.uniform(0.5, 0.9), 2)

        items = generate_items(department, charge_amount)
        # 7 天内分散退费
        timestamp = base_time + timedelta(
            days=i * random.randint(0, 6),
            hours=start_hour + i
        )

        record = RefundRecord(
            patient_id=patient_id,
            invoice_id=invoice_id,
            timestamp=timestamp.isoformat(),
            department=department,
            charge_amount=charge_amount,
            refund_amount=refund_amount,
            items=items,
            record_type="high_freq_refund"
        )
        records.append(record)

    return records


def generate_refund_then_charge_records(
    base_time: datetime,
    patient_counter: int,
    invoice_counter: int,
) -> List[RefundRecord]:
    """生成退费后立即再缴费异常记录（退费后 5 分钟内同科室再缴费）"""
    config = SIMULATOR_CONFIG
    patient_id = f"{config['patient_id_prefix']}{str(patient_counter).zfill(6)}"
    department = random.choice(config["departments"])

    # 退费记录
    refund_invoice_id = f"{config['invoice_id_prefix']}{str(invoice_counter).zfill(10)}"
    refund_charge_amount = round(random.uniform(200, 800), 2)
    refund_items = generate_items(department, refund_charge_amount)
    refund_timestamp = base_time + timedelta(hours=random.randint(10, 15))

    refund_record = RefundRecord(
        patient_id=patient_id,
        invoice_id=refund_invoice_id,
        timestamp=refund_timestamp.isoformat(),
        department=department,
        charge_amount=refund_charge_amount,
        refund_amount=refund_charge_amount,
        items=refund_items,
        record_type="refund_then_charge"
    )

    # 立即再缴费（2-4 分钟后）
    charge_invoice_id = f"{config['invoice_id_prefix']}{str(invoice_counter + 1).zfill(10)}"
    charge_amount = round(random.uniform(200, 800), 2)
    charge_items = generate_items(department, charge_amount)
    charge_timestamp = refund_timestamp + timedelta(minutes=random.randint(2, 4))

    charge_record = RefundRecord(
        patient_id=patient_id,
        invoice_id=charge_invoice_id,
        timestamp=charge_timestamp.isoformat(),
        department=department,
        charge_amount=charge_amount,
        refund_amount=0,
        items=charge_items,
        record_type="refund_then_charge_charge"
    )

    return [refund_record, charge_record]


def generate_large_refund_record(
    base_time: datetime,
    patient_counter: int,
    invoice_counter: int,
) -> RefundRecord:
    """生成大额退费异常记录（单笔退费超过阈值）"""
    config = SIMULATOR_CONFIG
    patient_id = f"{config['patient_id_prefix']}{str(patient_counter).zfill(6)}"
    invoice_id = f"{config['invoice_id_prefix']}{str(invoice_counter).zfill(10)}"

    department = random.choice(config["departments"])
    # 大额退费：1500 - 5000 元
    charge_amount = round(random.uniform(2000, 6000), 2)
    refund_amount = round(charge_amount * random.uniform(0.8, 1.0), 2)  # 退费比例较高

    items = generate_items(department, charge_amount)
    timestamp = base_time + timedelta(
        hours=random.randint(9, 16),
        minutes=random.randint(0, 59)
    )

    return RefundRecord(
        patient_id=patient_id,
        invoice_id=invoice_id,
        timestamp=timestamp.isoformat(),
        department=department,
        charge_amount=charge_amount,
        refund_amount=refund_amount,
        items=items,
        record_type="large_refund"
    )


def generate_abnormal_time_records(
    base_time: datetime,
    patient_counter: int,
    invoice_counter: int,
    normal_count: int = 5,
    abnormal_count: int = 3,
) -> List[RefundRecord]:
    """生成异常时间模式记录（非工作时间退费）"""
    config = SIMULATOR_CONFIG
    patient_id = f"{config['patient_id_prefix']}{str(patient_counter).zfill(6)}"

    records = []

    # 正常工作时间退费记录
    for i in range(normal_count):
        invoice_id = f"{config['invoice_id_prefix']}{str(invoice_counter + i).zfill(10)}"
        department = random.choice(config["departments"])
        charge_amount = round(random.uniform(100, 800), 2)
        refund_amount = round(charge_amount * random.uniform(0.5, 0.8), 2)

        items = generate_items(department, charge_amount)
        # 工作时间：8:00 - 18:00
        timestamp = base_time + timedelta(
            days=random.randint(0, 3),
            hours=random.randint(8, 17),
            minutes=random.randint(0, 59)
        )

        record = RefundRecord(
            patient_id=patient_id,
            invoice_id=invoice_id,
            timestamp=timestamp.isoformat(),
            department=department,
            charge_amount=charge_amount,
            refund_amount=refund_amount,
            items=items,
            record_type="abnormal_time_normal"
        )
        records.append(record)

    # 非工作时间退费记录
    for i in range(abnormal_count):
        invoice_id = f"{config['invoice_id_prefix']}{str(invoice_counter + normal_count + i).zfill(10)}"
        department = random.choice(config["departments"])
        charge_amount = round(random.uniform(100, 800), 2)
        refund_amount = round(charge_amount * random.uniform(0.5, 0.8), 2)

        items = generate_items(department, charge_amount)
        # 非工作时间：22:00 - 06:00
        hour = random.choice([22, 23, 0, 1, 2, 3, 4, 5])
        timestamp = base_time + timedelta(
            days=random.randint(0, 3),
            hours=hour,
            minutes=random.randint(0, 59)
        )

        record = RefundRecord(
            patient_id=patient_id,
            invoice_id=invoice_id,
            timestamp=timestamp.isoformat(),
            department=department,
            charge_amount=charge_amount,
            refund_amount=refund_amount,
            items=items,
            record_type="abnormal_time"
        )
        records.append(record)

    return records


def generate_dataset(
    normal_count: int = 100,
    anomaly_counts: Optional[Dict[str, int]] = None,
    output_file: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """
    生成混合数据集

    Args:
        normal_count: 正常退费记录数量
        anomaly_counts: 各类型异常记录数量，格式 {"type": count}
        output_file: 输出文件路径

    Returns:
        退费记录列表
    """
    if anomaly_counts is None:
        anomaly_counts = {
            "equal_refund": 20,
            "high_freq_refund": 20,
            "refund_then_charge": 20,
            "large_refund": 20,
        }

    records: List[RefundRecord] = []
    patient_counter = 1
    invoice_counter = 1

    base_time = datetime(2024, 1, 1, 0, 0, 0)

    # 生成正常记录
    for i in range(normal_count):
        record = generate_normal_record(
            base_time=base_time + timedelta(days=i // 10),
            patient_counter=patient_counter,
            invoice_counter=invoice_counter,
        )
        records.append(record)
        patient_counter += 1
        invoice_counter += 1

    # 生成等额退费异常
    for i in range(anomaly_counts.get("equal_refund", 20) // 2):
        abnormal_records = generate_equal_refund_records(
            base_time=base_time + timedelta(days=normal_count + i * 3),
            patient_counter=patient_counter,
            invoice_counter=invoice_counter,
            count=2,
        )
        records.extend(abnormal_records)
        patient_counter += 1
        invoice_counter += 2

    # 生成高频退费异常
    for i in range(anomaly_counts.get("high_freq_refund", 20) // 4):
        abnormal_records = generate_high_freq_refund_records(
            base_time=base_time + timedelta(days=normal_count + i * 5),
            patient_counter=patient_counter,
            invoice_counter=invoice_counter,
            count=4,
        )
        records.extend(abnormal_records)
        patient_counter += 1
        invoice_counter += 4

    # 生成退费后立即再缴费异常
    for i in range(anomaly_counts.get("refund_then_charge", 20) // 2):
        abnormal_records = generate_refund_then_charge_records(
            base_time=base_time + timedelta(days=normal_count + i * 2),
            patient_counter=patient_counter,
            invoice_counter=invoice_counter,
        )
        records.extend(abnormal_records)
        patient_counter += 1
        invoice_counter += 2

    # 生成大额退费异常
    for i in range(anomaly_counts.get("large_refund", 20)):
        record = generate_large_refund_record(
            base_time=base_time + timedelta(days=normal_count + i),
            patient_counter=patient_counter,
            invoice_counter=invoice_counter,
        )
        records.append(record)
        patient_counter += 1
        invoice_counter += 1

    # 随机打乱记录顺序
    random.shuffle(records)

    # 转换为字典列表
    result = [r.to_dict() for r in records]

    # 输出到文件
    if output_file:
        output_file.parent.mkdir(parents=True, exist_ok=True)
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"数据集已生成：{output_file}")
        print(f"  - 正常记录：{sum(1 for r in result if r['record_type'] == 'normal')}")
        print(f"  - 等额退费：{sum(1 for r in result if r['record_type'] == 'equal_refund')}")
        print(f"  - 高频退费：{sum(1 for r in result if r['record_type'] == 'high_freq_refund')}")
        print(f"  - 退费后再缴费：{sum(1 for r in result if r['record_type'] == 'refund_then_charge')}")
        print(f"  - 大额退费：{sum(1 for r in result if r['record_type'] == 'large_refund')}")
        print(f"  - 总记录数：{len(result)}")

    return result


def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(description="生成门诊退费模拟数据")
    parser.add_argument(
        "--output", "-o",
        type=Path,
        default=DATA_DIR / "sample_refunds.json",
        help="输出文件路径"
    )
    parser.add_argument(
        "--normal", "-n",
        type=int,
        default=100,
        help="正常记录数量"
    )
    parser.add_argument(
        "--anomaly", "-a",
        type=int,
        default=80,
        help="异常记录总数"
    )

    args = parser.parse_args()

    # 计算各类型异常数量
    anomaly_counts = {
        "equal_refund": args.anomaly // 4,
        "high_freq_refund": args.anomaly // 4,
        "refund_then_charge": args.anomaly // 4,
        "large_refund": args.anomaly // 4,
    }

    generate_dataset(
        normal_count=args.normal,
        anomaly_counts=anomaly_counts,
        output_file=args.output,
    )


if __name__ == "__main__":
    main()
