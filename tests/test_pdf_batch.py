"""
PDF 批量处理测试
测试多进程 PDF OCR 处理和结果去重
"""

import unittest
import sys
import os
from pathlib import Path

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from ocr_engine import create_ocr_engine, TesseractOCREngine


class TestDeduplicateResults(unittest.TestCase):
    """测试 OCR 结果去重"""

    def test_deduplicate_basic(self):
        """测试基本去重功能"""
        engine = TesseractOCREngine()

        results = [
            {"invoice_id": "INV001", "timestamp": "2024-01-01", "department": "内科", "charge_amount": "100.00"},
            {"invoice_id": "INV001", "timestamp": "2024-01-01", "department": "内科", "charge_amount": "100.00"},  # 重复
            {"invoice_id": "INV002", "timestamp": "2024-01-02", "department": "外科", "charge_amount": "200.00"},
        ]

        deduplicated = engine.deduplicate_results(results)

        # 应该去重成 2 条
        self.assertEqual(len(deduplicated), 2)
        self.assertEqual(deduplicated[0]["invoice_id"], "INV001")
        self.assertEqual(deduplicated[1]["invoice_id"], "INV002")

    def test_deduplicate_empty_results(self):
        """测试空结果"""
        engine = TesseractOCREngine()
        results = []

        deduplicated = engine.deduplicate_results(results)
        self.assertEqual(len(deduplicated), 0)

    def test_deduplicate_all_same(self):
        """测试全部相同的结果"""
        engine = TesseractOCREngine()

        results = [
            {"invoice_id": "INV001", "timestamp": "2024-01-01", "department": "内科"},
            {"invoice_id": "INV001", "timestamp": "2024-01-01", "department": "内科"},
            {"invoice_id": "INV001", "timestamp": "2024-01-01", "department": "内科"},
        ]

        deduplicated = engine.deduplicate_results(results)
        self.assertEqual(len(deduplicated), 1)

    def test_deduplicate_different_fields(self):
        """测试不同字段的记录不被去重"""
        engine = TesseractOCREngine()

        results = [
            {"invoice_id": "INV001", "timestamp": "2024-01-01", "department": "内科"},
            {"invoice_id": "INV001", "timestamp": "2024-01-02", "department": "内科"},  # 不同时间
            {"invoice_id": "INV001", "timestamp": "2024-01-01", "department": "外科"},  # 不同科室
        ]

        deduplicated = engine.deduplicate_results(results)
        self.assertEqual(len(deduplicated), 3)

    def test_deduplicate_with_empty_invoice_id(self):
        """测试空 invoice_id 的记录"""
        engine = TesseractOCREngine()

        results = [
            {"invoice_id": None, "raw_text": ""},  # 空记录应被跳过
            {"invoice_id": "INV001", "timestamp": "2024-01-01", "department": "内科"},
        ]

        deduplicated = engine.deduplicate_results(results)
        # 空记录应被跳过，只有 1 条
        self.assertEqual(len(deduplicated), 1)
        self.assertEqual(deduplicated[0]["invoice_id"], "INV001")


class TestBatchProcessPDFConcurrent(unittest.TestCase):
    """测试并发 PDF 处理"""

    def test_batch_process_pdf_concurrent_method_exists(self):
        """测试 batch_process_pdf_concurrent 方法存在"""
        engine = TesseractOCREngine()

        # 检查方法存在
        self.assertTrue(hasattr(engine, "batch_process_pdf_concurrent"))
        self.assertTrue(callable(getattr(engine, "batch_process_pdf_concurrent")))

    def test_batch_process_pdf_concurrent_empty_list(self):
        """测试空列表"""
        engine = TesseractOCREngine()

        results = engine.batch_process_pdf_concurrent([])
        self.assertEqual(len(results), 0)

    def test_batch_process_pdf_concurrent_nonexistent_files(self):
        """测试不存在的文件"""
        engine = TesseractOCREngine()

        # 应该返回空结果而不是崩溃
        results = engine.batch_process_pdf_concurrent(["nonexistent.pdf"])
        self.assertEqual(len(results), 0)


class TestOCREngineIntegration(unittest.TestCase):
    """OCR 引擎集成测试"""

    def test_create_engine(self):
        """测试引擎创建"""
        try:
            engine = create_ocr_engine()
            self.assertIsNotNone(engine)
            print(f"使用引擎: {type(engine).__name__}")
        except Exception as e:
            self.skipTest(f"没有可用的 OCR 引擎: {e}")


if __name__ == "__main__":
    unittest.main(verbosity=2)