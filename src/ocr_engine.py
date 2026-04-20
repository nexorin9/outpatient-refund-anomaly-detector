"""
OCR 引擎封装模块
支持 PaddleOCR 和 Tesseract 两种后端，从票据图片中提取结构化字段
"""

import json
import logging
import os
import re
import subprocess
import tempfile
from abc import ABC, abstractmethod
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# 导入配置
try:
    from .config import OCR_CONFIG, TESSERACT_CONFIG
except ImportError:
    from config import OCR_CONFIG, TESSERACT_CONFIG

# 导入图像预处理
try:
    from .image_preprocessor import ImagePreprocessor, create_preprocessor, preprocess_for_ocr
except ImportError:
    from image_preprocessor import ImagePreprocessor, create_preprocessor, preprocess_for_ocr

logger = logging.getLogger(__name__)


class OCREngine(ABC):
    """OCR 引擎基类"""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}

    @abstractmethod
    def extract_fields_from_image(self, image_path: str) -> Dict[str, Any]:
        """
        从票据图片提取字段

        Args:
            image_path: 图片路径

        Returns:
            提取的字段字典，包含：金额、时间、科室、票据号
        """
        pass

    @abstractmethod
    def extract_fields_from_pdf(self, pdf_path: str) -> List[Dict[str, Any]]:
        """
        从 PDF 中提取票据字段

        Args:
            pdf_path: PDF 文件路径

        Returns:
            每页提取的字段列表
        """
        pass

    @abstractmethod
    def batch_process(self, directory: str) -> List[Dict[str, Any]]:
        """
        批量处理票据目录

        Args:
            directory: 票据目录路径

        Returns:
            处理结果列表
        """
        pass

    @abstractmethod
    def batch_process_pdf_concurrent(
        self,
        pdf_paths: List[str],
        max_workers: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        使用多进程并发处理多个 PDF 文件

        Args:
            pdf_paths: PDF 文件路径列表
            max_workers: 最大并发进程数，None 则自动选择

        Returns:
            所有 PDF 所有页面的处理结果列表
        """
        pass

    def deduplicate_results(
        self,
        results: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        对 OCR 结果进行去重

        基于 invoice_id、timestamp、department 的组合进行去重

        Args:
            results: OCR 结果列表

        Returns:
            去重后的结果列表
        """
        seen: set = set()
        deduplicated: List[Dict[str, Any]] = []

        for result in results:
            # 跳过空结果
            if not result.get("invoice_id") and not result.get("raw_text"):
                continue

            # 创建去重键
            key_parts = [
                result.get("invoice_id", ""),
                result.get("timestamp", ""),
                result.get("department", ""),
                str(result.get("charge_amount", "")),
                str(result.get("refund_amount", "")),
            ]
            key = "|".join(key_parts)

            if key not in seen:
                seen.add(key)
                deduplicated.append(result)

        logger.info(f"去重完成: {len(results)} -> {len(deduplicated)} 条记录")
        return deduplicated

    def is_available(self) -> bool:
        """检查引擎是否可用"""
        return True


class PaddleOCREngine(OCREngine):
    """PaddleOCR 引擎（支持中文票据识别）"""

    def __init__(self, config: Optional[Dict[str, Any]] = None, use_preprocessing: bool = True):
        super().__init__(config)
        self.ocr = None
        self.use_preprocessing = use_preprocessing
        self._initialize()

    def _initialize(self):
        """初始化 PaddleOCR"""
        try:
            from paddleocr import PaddleOCR

            ocr_config = self.config or OCR_CONFIG
            self.ocr = PaddleOCR(
                use_angle_cls=ocr_config.get("use_angle_cls", True),
                lang=ocr_config.get("lang", "ch"),
                use_gpu=ocr_config.get("use_gpu", False),
                det_db_thresh=ocr_config.get("det_db_thresh", 0.3),
                det_db_thresh_bin=ocr_config.get("det_db_thresh_bin", 0.5),
                rec_batch_num=ocr_config.get("rec_batch_num", 6),
            )
            logger.info("PaddleOCR 引擎初始化成功")
        except ImportError:
            logger.warning("PaddleOCR 未安装，将使用降级方案")
            self.ocr = None
        except Exception as e:
            logger.error(f"PaddleOCR 初始化失败: {e}")
            self.ocr = None

    def is_available(self) -> bool:
        return self.ocr is not None

    def _preprocess_image(self, image_path: str) -> Tuple[str, bool]:
        """
        预处理图片并返回处理后的临时文件路径

        Args:
            image_path: 原始图片路径

        Returns:
            (处理后的图片路径或原路径, 是否使用了预处理)
        """
        if not self.use_preprocessing:
            return image_path, False

        try:
            # 使用标准预处理配置
            preprocessed_path = image_path + ".preprocessed.png"
            result = preprocess_for_ocr(
                image_path,
                preprocessed_path,
                grayscale=True,
                denoise=True,
                binarize=True,
                binarize_method="otsu",
                deskew=True,
                remove_borders=False,
            )
            if result is not None:
                logger.debug(f"图片预处理完成: {image_path} -> {preprocessed_path}")
                return preprocessed_path, True
            return image_path, False
        except Exception as e:
            logger.warning(f"图片预处理失败，使用原图: {e}")
            return image_path, False

    def extract_fields_from_image(self, image_path: str) -> Dict[str, Any]:
        """
        从票据图片提取字段

        Args:
            image_path: 图片路径

        Returns:
            提取的字段字典
        """
        if not self.ocr:
            raise RuntimeError("PaddleOCR 引擎未初始化")

        # 预处理图片
        processed_path, was_preprocessed = self._preprocess_image(image_path)

        try:
            from paddleocr import PaddleOCR

            result = self.ocr.ocr(processed_path, cls=True)
            if not result or not result[0]:
                return self._empty_fields(image_path)

            # 合并所有文本行
            full_text = ""
            for line in result[0]:
                if len(line) >= 2:
                    full_text += line[1][0] + "\n"

            return self._parse_fields(image_path, full_text)

        except Exception as e:
            logger.error(f"PaddleOCR 处理图片失败 {image_path}: {e}")
            return self._empty_fields(image_path)

    def extract_fields_from_pdf(self, pdf_path: str) -> List[Dict[str, Any]]:
        """从 PDF 中提取票据字段"""
        try:
            from pdf2image import convert_from_path

            images = convert_from_path(pdf_path, dpi=200)
            results = []

            with tempfile.TemporaryDirectory() as temp_dir:
                for i, image in enumerate(images):
                    temp_path = os.path.join(temp_dir, f"page_{i}.png")
                    image.save(temp_path, "PNG")
                    fields = self.extract_fields_from_image(temp_path)
                    fields["page"] = i + 1
                    results.append(fields)

            return results

        except ImportError:
            logger.warning("pdf2image 未安装，尝试使用 pdftoppm")
            return self._pdf_to_images_fallback(pdf_path)
        except Exception as e:
            logger.error(f"PaddleOCR 处理 PDF 失败 {pdf_path}: {e}")
            return []

    def batch_process(self, directory: str) -> List[Dict[str, Any]]:
        """批量处理票据目录"""
        results = []
        dir_path = Path(directory)

        if not dir_path.exists():
            logger.error(f"目录不存在: {directory}")
            return results

        # 支持的图片格式
        extensions = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".pdf"}

        for file_path in sorted(dir_path.iterdir()):
            if file_path.suffix.lower() in extensions:
                try:
                    if file_path.suffix.lower() == ".pdf":
                        page_results = self.extract_fields_from_pdf(str(file_path))
                        results.extend(page_results)
                    else:
                        fields = self.extract_fields_from_image(str(file_path))
                        fields["file"] = str(file_path)
                        results.append(fields)
                except Exception as e:
                    logger.error(f"处理文件失败 {file_path}: {e}")

        return results

    def batch_process_pdf_concurrent(
        self,
        pdf_paths: List[str],
        max_workers: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        使用多进程并发处理多个 PDF 文件

        Args:
            pdf_paths: PDF 文件路径列表
            max_workers: 最大并发进程数，None 则自动选择

        Returns:
            所有 PDF 所有页面的处理结果列表
        """
        if not pdf_paths:
            return []

        if max_workers is None:
            import multiprocessing
            max_workers = min(multiprocessing.cpu_count(), len(pdf_paths))

        logger.info(f"开始并发处理 {len(pdf_paths)} 个 PDF 文件，使用 {max_workers} 个进程")

        all_results: List[Dict[str, Any]] = []

        # 使用 ProcessPoolExecutor 并发处理
        with ProcessPoolExecutor(max_workers=max_workers) as executor:
            # 提交所有任务
            future_to_pdf = {
                executor.submit(self._process_single_pdf, pdf_path): pdf_path
                for pdf_path in pdf_paths
            }

            # 收集结果
            for future in as_completed(future_to_pdf):
                pdf_path = future_to_pdf[future]
                try:
                    page_results = future.result()
                    all_results.extend(page_results)
                    logger.info(f"PDF 处理完成: {pdf_path}，共 {len(page_results)} 页")
                except Exception as e:
                    logger.error(f"PDF 处理失败 {pdf_path}: {e}")

        # 去重
        deduplicated_results = self.deduplicate_results(all_results)

        logger.info(f"PDF 并发处理完成: 共 {len(all_results)} 条，去重后 {len(deduplicated_results)} 条")
        return deduplicated_results

    def _process_single_pdf(self, pdf_path: str) -> List[Dict[str, Any]]:
        """
        处理单个 PDF 文件（供多进程调用）

        Args:
            pdf_path: PDF 文件路径

        Returns:
            该 PDF 所有页面的处理结果列表
        """
        try:
            from pdf2image import convert_from_path

            images = convert_from_path(pdf_path, dpi=200)
            results = []

            with tempfile.TemporaryDirectory() as temp_dir:
                for i, image in enumerate(images):
                    temp_path = os.path.join(temp_dir, f"page_{i}.png")
                    image.save(temp_path, "PNG")

                    # 在子进程中调用 extract_fields_from_image
                    fields = self.extract_fields_from_image(temp_path)
                    fields["page"] = i + 1
                    fields["source_pdf"] = pdf_path
                    results.append(fields)

            return results

        except ImportError:
            logger.warning(f"pdf2image 未安装，{pdf_path} 使用降级方案")
            return self._pdf_to_images_fallback(pdf_path)
        except Exception as e:
            logger.error(f"处理 PDF 失败 {pdf_path}: {e}")
            return []

    def _parse_fields(self, image_path: str, text: str) -> Dict[str, Any]:
        """解析文本提取字段"""
        fields = {
            "file": image_path,
            "invoice_id": None,
            "timestamp": None,
            "department": None,
            "charge_amount": None,
            "refund_amount": None,
            "patient_id": None,
            "raw_text": text,
        }

        # 提取票据号（通常是 INV 开头或一串数字）
        invoice_patterns = [
            r"(INV\d{10,})",
            r"票据号[：:]\s*(\d+)",
            r"发票号[：:]\s*(\d+)",
            r"编号[：:]\s*([A-Z0-9]+)",
        ]
        for pattern in invoice_patterns:
            match = re.search(pattern, text)
            if match:
                fields["invoice_id"] = match.group(1)
                break

        # 提取金额
        amount_patterns = [
            r"缴费[额：:]\s*(\d+\.?\d*)",
            r"金额[：:]\s*(\d+\.?\d*)",
            r"合计[：:]\s*(\d+\.?\d*)",
            r"¥\s*(\d+\.?\d*)",
            r"(\d+\.\d{2})",
        ]
        amounts = []
        for pattern in amount_patterns:
            for match in re.finditer(pattern, text):
                value = float(match.group(1))
                if 0 < value < 100000:  # 合理金额范围
                    amounts.append(value)

        if amounts:
            amounts.sort(reverse=True)
            fields["charge_amount"] = amounts[0] if amounts else None
            # 退费金额通常较小或等于缴费金额
            if len(amounts) > 1:
                fields["refund_amount"] = amounts[-1]

        # 提取日期时间
        datetime_patterns = [
            r"(\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{2}:\d{2})",
            r"(\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{2})",
            r"(\d{4}[-/]\d{1,2}[-/]\d{1,2})",
        ]
        for pattern in datetime_patterns:
            match = re.search(pattern, text)
            if match:
                try:
                    date_str = match.group(1)
                    for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S", "%Y/%m/%d %H:%M", "%Y-%m-%d", "%Y/%m/%d"]:
                        try:
                            fields["timestamp"] = datetime.strptime(date_str, fmt).isoformat()
                            break
                        except ValueError:
                            continue
                except Exception:
                    pass
                break

        # 提取科室
        department_keywords = [
            "内科", "外科", "儿科", "妇科", "骨科",
            "眼科", "耳鼻喉科", "皮肤科", "口腔科", "中医科",
            "急诊科", "ICU", "手术室", "化验室", "放射科",
        ]
        for dept in department_keywords:
            if dept in text:
                fields["department"] = dept
                break

        # 提取患者ID
        patient_patterns = [
            r"(P\d{6})",
            r"患者ID[：:]\s*([A-Z0-9]+)",
            r"病历号[：:]\s*(\d+)",
        ]
        for pattern in patient_patterns:
            match = re.search(pattern, text)
            if match:
                fields["patient_id"] = match.group(1)
                break

        return fields

    def _empty_fields(self, image_path: str) -> Dict[str, Any]:
        """返回空字段"""
        return {
            "file": image_path,
            "invoice_id": None,
            "timestamp": None,
            "department": None,
            "charge_amount": None,
            "refund_amount": None,
            "patient_id": None,
            "raw_text": "",
        }

    def _pdf_to_images_fallback(self, pdf_path: str) -> List[Dict[str, Any]]:
        """使用 pdftoppm 降级处理 PDF"""
        results = []
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                # 使用 pdftoppm 转换 PDF 为图片
                subprocess.run(
                    ["pdftoppm", "-png", "-r", "200", pdf_path, os.path.join(temp_dir, "page")],
                    check=True,
                    capture_output=True,
                )
                for i, img_file in enumerate(sorted(Path(temp_dir).glob("page-*.png"))):
                    fields = self.extract_fields_from_image(str(img_file))
                    fields["page"] = i + 1
                    results.append(fields)
        except FileNotFoundError:
            logger.error("pdftoppm 未安装，无法处理 PDF")
        except subprocess.CalledProcessError as e:
            logger.error(f"pdftoppm 处理失败: {e}")

        return results


class TesseractOCREngine(OCREngine):
    """Tesseract OCR 引擎（作为 PaddleOCR 的降级方案）"""

    def __init__(self, config: Optional[Dict[str, Any]] = None, use_preprocessing: bool = True):
        super().__init__(config)
        self.use_preprocessing = use_preprocessing
        self._check_installation()

    def _check_installation(self):
        """检查 Tesseract 是否安装"""
        try:
            result = subprocess.run(
                ["tesseract", "--version"],
                capture_output=True,
                text=True,
                check=True,
            )
            logger.info(f"Tesseract 可用: {result.stdout.split()[1]}")
        except FileNotFoundError:
            logger.error("Tesseract 未安装")
        except subprocess.CalledProcessError as e:
            logger.error(f"Tesseract 检查失败: {e}")

    def is_available(self) -> bool:
        """检查 Tesseract 是否可用"""
        try:
            subprocess.run(
                ["tesseract", "--version"],
                capture_output=True,
                check=True,
            )
            return True
        except (FileNotFoundError, subprocess.CalledProcessError):
            return False

    def _preprocess_image(self, image_path: str) -> Tuple[str, bool]:
        """
        预处理图片并返回处理后的临时文件路径

        Args:
            image_path: 原始图片路径

        Returns:
            (处理后的图片路径或原路径, 是否使用了预处理)
        """
        if not self.use_preprocessing:
            return image_path, False

        try:
            preprocessed_path = image_path + ".preprocessed.png"
            result = preprocess_for_ocr(
                image_path,
                preprocessed_path,
                grayscale=True,
                denoise=True,
                binarize=True,
                binarize_method="otsu",
                deskew=True,
                remove_borders=False,
            )
            if result is not None:
                logger.debug(f"图片预处理完成: {image_path} -> {preprocessed_path}")
                return preprocessed_path, True
            return image_path, False
        except Exception as e:
            logger.warning(f"图片预处理失败，使用原图: {e}")
            return image_path, False

    def extract_fields_from_image(self, image_path: str) -> Dict[str, Any]:
        """从票据图片提取字段"""
        if not self.is_available():
            raise RuntimeError("Tesseract OCR 引擎不可用")

        # 预处理图片
        processed_path, was_preprocessed = self._preprocess_image(image_path)

        try:
            # 使用 Tesseract 提取文本
            result = subprocess.run(
                [
                    "tesseract",
                    processed_path,
                    "stdout",
                    "-l", self.config.get("lang", "chi_sim+eng") if self.config else "chi_sim+eng",
                    "--oem", "3",
                    "--psm", "6",
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            text = result.stdout
            return self._parse_fields(image_path, text)

        except subprocess.CalledProcessError as e:
            logger.error(f"Tesseract 处理图片失败 {image_path}: {e}")
            return self._empty_fields(image_path)

    def extract_fields_from_pdf(self, pdf_path: str) -> List[Dict[str, Any]]:
        """从 PDF 中提取票据字段"""
        try:
            from pdf2image import convert_from_path

            images = convert_from_path(pdf_path, dpi=200)
            results = []

            with tempfile.TemporaryDirectory() as temp_dir:
                for i, image in enumerate(images):
                    temp_path = os.path.join(temp_dir, f"page_{i}.png")
                    image.save(temp_path, "PNG")
                    fields = self.extract_fields_from_image(temp_path)
                    fields["page"] = i + 1
                    results.append(fields)

            return results

        except ImportError:
            logger.warning("pdf2image 未安装")
            return []
        except Exception as e:
            logger.error(f"Tesseract 处理 PDF 失败 {pdf_path}: {e}")
            return []

    def batch_process(self, directory: str) -> List[Dict[str, Any]]:
        """批量处理票据目录"""
        results = []
        dir_path = Path(directory)

        if not dir_path.exists():
            logger.error(f"目录不存在: {directory}")
            return results

        extensions = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".pdf"}

        for file_path in sorted(dir_path.iterdir()):
            if file_path.suffix.lower() in extensions:
                try:
                    if file_path.suffix.lower() == ".pdf":
                        page_results = self.extract_fields_from_pdf(str(file_path))
                        results.extend(page_results)
                    else:
                        fields = self.extract_fields_from_image(str(file_path))
                        fields["file"] = str(file_path)
                        results.append(fields)
                except Exception as e:
                    logger.error(f"处理文件失败 {file_path}: {e}")

        return results

    def batch_process_pdf_concurrent(
        self,
        pdf_paths: List[str],
        max_workers: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        使用多进程并发处理多个 PDF 文件

        Args:
            pdf_paths: PDF 文件路径列表
            max_workers: 最大并发进程数，None 则自动选择

        Returns:
            所有 PDF 所有页面的处理结果列表
        """
        if not pdf_paths:
            return []

        if max_workers is None:
            import multiprocessing
            max_workers = min(multiprocessing.cpu_count(), len(pdf_paths))

        logger.info(f"开始并发处理 {len(pdf_paths)} 个 PDF 文件，使用 {max_workers} 个进程")

        all_results: List[Dict[str, Any]] = []

        # 使用 ProcessPoolExecutor 并发处理
        with ProcessPoolExecutor(max_workers=max_workers) as executor:
            # 提交所有任务
            future_to_pdf = {
                executor.submit(self._process_single_pdf, pdf_path): pdf_path
                for pdf_path in pdf_paths
            }

            # 收集结果
            for future in as_completed(future_to_pdf):
                pdf_path = future_to_pdf[future]
                try:
                    page_results = future.result()
                    all_results.extend(page_results)
                    logger.info(f"PDF 处理完成: {pdf_path}，共 {len(page_results)} 页")
                except Exception as e:
                    logger.error(f"PDF 处理失败 {pdf_path}: {e}")

        # 去重
        deduplicated_results = self.deduplicate_results(all_results)

        logger.info(f"PDF 并发处理完成: 共 {len(all_results)} 条，去重后 {len(deduplicated_results)} 条")
        return deduplicated_results

    def _process_single_pdf(self, pdf_path: str) -> List[Dict[str, Any]]:
        """
        处理单个 PDF 文件（供多进程调用）

        Args:
            pdf_path: PDF 文件路径

        Returns:
            该 PDF 所有页面的处理结果列表
        """
        try:
            from pdf2image import convert_from_path

            images = convert_from_path(pdf_path, dpi=200)
            results = []

            with tempfile.TemporaryDirectory() as temp_dir:
                for i, image in enumerate(images):
                    temp_path = os.path.join(temp_dir, f"page_{i}.png")
                    image.save(temp_path, "PNG")

                    # 在子进程中调用 extract_fields_from_image
                    fields = self.extract_fields_from_image(temp_path)
                    fields["page"] = i + 1
                    fields["source_pdf"] = pdf_path
                    results.append(fields)

            return results

        except ImportError:
            logger.warning(f"pdf2image 未安装，{pdf_path} 使用降级方案")
            return self._pdf_to_images_fallback(pdf_path)
        except Exception as e:
            logger.error(f"处理 PDF 失败 {pdf_path}: {e}")
            return []

    def _parse_fields(self, image_path: str, text: str) -> Dict[str, Any]:
        """解析文本提取字段"""
        fields = {
            "file": image_path,
            "invoice_id": None,
            "timestamp": None,
            "department": None,
            "charge_amount": None,
            "refund_amount": None,
            "patient_id": None,
            "raw_text": text,
        }

        # 提取票据号
        invoice_patterns = [
            r"(INV\d{10,})",
            r"票据号[：:]\s*(\d+)",
            r"发票号[：:]\s*(\d+)",
            r"编号[：:]\s*([A-Z0-9]+)",
        ]
        for pattern in invoice_patterns:
            match = re.search(pattern, text)
            if match:
                fields["invoice_id"] = match.group(1)
                break

        # 提取金额
        amount_patterns = [
            r"缴费[额：:]\s*(\d+\.?\d*)",
            r"金额[：:]\s*(\d+\.?\d*)",
            r"合计[：:]\s*(\d+\.?\d*)",
            r"¥\s*(\d+\.?\d*)",
            r"(\d+\.\d{2})",
        ]
        amounts = []
        for pattern in amount_patterns:
            for match in re.finditer(pattern, text):
                try:
                    value = float(match.group(1))
                    if 0 < value < 100000:
                        amounts.append(value)
                except ValueError:
                    pass

        if amounts:
            amounts.sort(reverse=True)
            fields["charge_amount"] = amounts[0] if amounts else None
            if len(amounts) > 1:
                fields["refund_amount"] = amounts[-1]

        # 提取日期时间
        datetime_patterns = [
            r"(\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{2}:\d{2})",
            r"(\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{2})",
            r"(\d{4}[-/]\d{1,2}[-/]\d{1,2})",
        ]
        for pattern in datetime_patterns:
            match = re.search(pattern, text)
            if match:
                try:
                    date_str = match.group(1)
                    for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S", "%Y/%m/%d %H:%M", "%Y-%m-%d", "%Y/%m/%d"]:
                        try:
                            fields["timestamp"] = datetime.strptime(date_str, fmt).isoformat()
                            break
                        except ValueError:
                            continue
                except Exception:
                    pass
                break

        # 提取科室
        department_keywords = [
            "内科", "外科", "儿科", "妇科", "骨科",
            "眼科", "耳鼻喉科", "皮肤科", "口腔科", "中医科",
            "急诊科", "ICU", "手术室", "化验室", "放射科",
        ]
        for dept in department_keywords:
            if dept in text:
                fields["department"] = dept
                break

        # 提取患者ID
        patient_patterns = [
            r"(P\d{6})",
            r"患者ID[：:]\s*([A-Z0-9]+)",
            r"病历号[：:]\s*(\d+)",
        ]
        for pattern in patient_patterns:
            match = re.search(pattern, text)
            if match:
                fields["patient_id"] = match.group(1)
                break

        return fields

    def _empty_fields(self, image_path: str) -> Dict[str, Any]:
        """返回空字段"""
        return {
            "file": image_path,
            "invoice_id": None,
            "timestamp": None,
            "department": None,
            "charge_amount": None,
            "refund_amount": None,
            "patient_id": None,
            "raw_text": "",
        }


def create_ocr_engine(
    engine: Optional[str] = None,
    config: Optional[Dict[str, Any]] = None,
    use_preprocessing: bool = True
) -> OCREngine:
    """
    创建 OCR 引擎实例，带 fallback 机制

    Args:
        engine: 引擎类型，"paddleocr" 或 "tesseract"
        config: 引擎配置
        use_preprocessing: 是否使用图像预处理

    Returns:
        OCR 引擎实例
    """
    if engine is None:
        engine = OCR_CONFIG.get("engine", "paddleocr")

    if engine == "paddleocr":
        paddle_engine = PaddleOCREngine(config, use_preprocessing=use_preprocessing)
        if paddle_engine.is_available():
            logger.info("使用 PaddleOCR 引擎")
            return paddle_engine
        else:
            logger.warning("PaddleOCR 不可用，降级到 Tesseract")

    # 降级到 Tesseract
    tesseract_engine = TesseractOCREngine(config, use_preprocessing=use_preprocessing)
    if tesseract_engine.is_available():
        logger.info("使用 Tesseract OCR 引擎")
        return tesseract_engine

    raise RuntimeError("没有可用的 OCR 引擎，请安装 PaddleOCR 或 Tesseract")


def main():
    """测试 OCR 引擎"""
    import argparse

    parser = argparse.ArgumentParser(description="测试 OCR 引擎")
    parser.add_argument("file", nargs="?", help="票据文件路径或目录")
    parser.add_argument("--engine", "-e", choices=["paddleocr", "tesseract"], help="指定 OCR 引擎")
    parser.add_argument("--batch", "-b", action="store_true", help="批量处理目录")
    parser.add_argument("--test", "-t", action="store_true", help="运行 OCR 引擎测试模式")

    args = parser.parse_args()

    # 测试模式
    if args.test:
        print("=" * 60)
        print("OCR 引擎测试模式")
        print("=" * 60)

        # 测试 Tesseract 可用性
        tesseract_engine = TesseractOCREngine()
        tesseract_available = tesseract_engine.is_available()
        print(f"\n1. Tesseract OCR 可用性: {'✓ 可用' if tesseract_available else '✗ 不可用'}")

        # 测试 PaddleOCR 可用性
        try:
            from paddleocr import PaddleOCR
            paddle_engine = PaddleOCREngine()
            paddle_available = paddle_engine.is_available()
            print(f"2. PaddleOCR 可用性: {'✓ 可用' if paddle_available else '✗ 不可用'}")
        except ImportError:
            print("2. PaddleOCR 可用性: ✗ 未安装")
            paddle_available = False

        # 测试 fallback 机制
        print("\n3. Fallback 机制测试:")
        try:
            engine = create_ocr_engine()
            print(f"   当前使用引擎: {type(engine).__name__}")
            print(f"   引擎可用: ✓")
        except RuntimeError as e:
            print(f"   引擎创建失败: {e}")

        # 测试文件格式支持
        print("\n4. 支持的文件格式:")
        print("   - PNG: ✓")
        print("   - JPEG: ✓")
        print("   - PDF: ✓ (需要 pdf2image 或 pdftoppm)")
        print("   - BMP: ✓")
        print("   - TIFF: ✓")

        # 如果有测试图片，进行实际识别测试
        if args.file and Path(args.file).exists():
            print(f"\n5. 实际识别测试 (文件: {args.file}):")
            try:
                engine = create_ocr_engine(args.engine)
                if Path(args.file).is_dir():
                    results = engine.batch_process(args.file)
                    print(f"   批量处理完成: {len(results)} 条记录")
                else:
                    result = engine.extract_fields_from_image(args.file)
                    print(f"   票据号: {result.get('invoice_id', 'N/A')}")
                    print(f"   科室: {result.get('department', 'N/A')}")
                    print(f"   缴费金额: {result.get('charge_amount', 'N/A')}")
                    print(f"   退费金额: {result.get('refund_amount', 'N/A')}")
                    print(f"   时间: {result.get('timestamp', 'N/A')}")
            except Exception as e:
                print(f"   识别失败: {e}")
        elif args.file:
            print(f"\n5. 文件不存在: {args.file}")
        else:
            print("\n5. 实际识别测试: 未指定文件 (跳过)")

        print("\n" + "=" * 60)
        print("测试完成")
        print("=" * 60)
        return 0

    # 配置日志
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    try:
        engine = create_ocr_engine(args.engine)

        if args.batch:
            results = engine.batch_process(args.file)
            print(f"批量处理完成，共 {len(results)} 条记录")
            for r in results[:5]:
                print(json.dumps(r, ensure_ascii=False, indent=2))
        else:
            if Path(args.file).is_dir():
                results = engine.batch_process(args.file)
            else:
                results = [engine.extract_fields_from_image(args.file)]
            print(json.dumps(results, ensure_ascii=False, indent=2))

    except Exception as e:
        print(f"错误: {e}")
        return 1

    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())