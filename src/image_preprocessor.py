"""
图像预处理模块
对票据图片进行预处理以提升 OCR 识别准确率
"""

import logging
from typing import Optional, Tuple

import cv2
import numpy as np

logger = logging.getLogger(__name__)


def load_image(image_path: str) -> Optional[np.ndarray]:
    """
    加载图片

    Args:
        image_path: 图片路径

    Returns:
        numpy array of image, or None if failed
    """
    try:
        img = cv2.imread(image_path)
        if img is None:
            logger.error(f"无法加载图片: {image_path}")
            return None
        return img
    except Exception as e:
        logger.error(f"加载图片失败 {image_path}: {e}")
        return None


def save_image(image: np.ndarray, output_path: str) -> bool:
    """
    保存图片

    Args:
        image: numpy array of image
        output_path: 输出路径

    Returns:
        True if successful, False otherwise
    """
    try:
        cv2.imwrite(output_path, image)
        return True
    except Exception as e:
        logger.error(f"保存图片失败 {output_path}: {e}")
        return False


def grayscale(image: np.ndarray) -> np.ndarray:
    """
    将图片转换为灰度图

    Args:
        image: 原始 BGR 图片

    Returns:
        灰度图
    """
    if len(image.shape) == 2:
        # 已经是灰度图
        return image
    elif len(image.shape) == 3:
        return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    else:
        logger.warning("无法识别的图片格式，返回原图")
        return image


def denoise(image: np.ndarray, strength: int = 10) -> np.ndarray:
    """
    对图片进行去噪处理

    Args:
        image: 输入图片（灰度或彩色）
        strength: 去噪强度，值越大去噪越强但可能丢失细节

    Returns:
        去噪后的图片
    """
    if len(image.shape) == 3:
        # 彩色图片去噪
        return cv2.fastNlMeansDenoisingColored(image, None, strength, strength, 7, 21)
    else:
        # 灰度图去噪
        return cv2.fastNlMeansDenoising(image, None, strength, 7, 21)


def binarize(image: np.ndarray, method: str = "otsu", threshold: Optional[int] = None) -> np.ndarray:
    """
    对图片进行二值化处理

    Args:
        image: 输入灰度图
        method: 二值化方法，"otsu"（自动计算阈值）或 "adaptive"（自适应阈值）或 "fixed"（固定阈值）
        threshold: 固定阈值（当 method="fixed" 时使用）

    Returns:
        二值化后的图片
    """
    if len(image.shape) == 3:
        image = grayscale(image)

    if method == "otsu":
        # Otsu 自动阈值二值化
        _, binary = cv2.threshold(image, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        logger.debug(f"Otsu 自动计算阈值: {_}")
    elif method == "adaptive":
        # 自适应阈值二值化
        binary = cv2.adaptiveThreshold(
            image, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY, 11, 2
        )
    elif method == "fixed":
        # 固定阈值二值化
        if threshold is None:
            threshold = 127
        _, binary = cv2.threshold(image, threshold, 255, cv2.THRESH_BINARY)
    else:
        logger.warning(f"未知的二值化方法: {method}，使用 Otsu")
        _, binary = cv2.threshold(image, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    return binary


def deskew(image: np.ndarray) -> np.ndarray:
    """
    校正图片倾斜角度

    Args:
        image: 输入二值化图片

    Returns:
        校正后的图片
    """
    if len(image.shape) == 3:
        image = grayscale(image)

    # 计算文本倾斜角度
    coords = np.column_stack(np.where(image > 0))
    if len(coords) == 0:
        return image

    angle = cv2.minAreaRect(coords)[-1]

    # 调整角度
    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle

    # 如果角度太小，跳过校正
    if abs(angle) < 0.5:
        return image

    # 旋转图片
    (h, w) = image.shape[:2]
    center = (w // 2, h // 2)
    M = cv2.getRotationMatrix2D(center, angle, 1.0)
    rotated = cv2.warpAffine(
        image, M, (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE
    )

    return rotated


def remove_borders(image: np.ndarray, threshold: int = 10) -> np.ndarray:
    """
    去除图片边框

    Args:
        image: 输入图片
        threshold: 边框阈值

    Returns:
        去除边框后的图片
    """
    if len(image.shape) == 3:
        gray = grayscale(image)
    else:
        gray = image

    # 查找非白色区域
    coords = cv2.findNonZero(255 - gray)
    if coords is None:
        return image

    x, y, w, h = cv2.boundingRect(coords)

    # 添加一些边距
    margin = 5
    x = max(0, x - margin)
    y = max(0, y - margin)
    w = min(image.shape[1] - x, w + 2 * margin)
    h = min(image.shape[0] - y, h + 2 * margin)

    if len(image.shape) == 3:
        return image[y:y+h, x:x+w]
    else:
        return image[y:y+h, x:x+w]


def resize_image(image: np.ndarray, max_width: int = 2000, max_height: int = 2000) -> np.ndarray:
    """
    调整图片大小，保持宽高比

    Args:
        image: 输入图片
        max_width: 最大宽度
        max_height: 最大高度

    Returns:
        调整后的图片
    """
    h, w = image.shape[:2]

    # 计算缩放比例
    scale = min(max_width / w, max_height / h, 1.0)

    if scale >= 1.0:
        return image

    new_w = int(w * scale)
    new_h = int(h * scale)

    return cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA)


def preprocess_for_ocr(
    image_path: str,
    output_path: Optional[str] = None,
    grayscale: bool = True,
    denoise: bool = True,
    binarize: bool = True,
    binarize_method: str = "otsu",
    deskew: bool = True,
    remove_borders: bool = False,
) -> Optional[np.ndarray]:
    """
    完整的 OCR 预处理流程

    Args:
        image_path: 输入图片路径
        output_path: 输出图片路径（可选）
        grayscale: 是否转灰度图
        denoise: 是否去噪
        binarize: 是否二值化
        binarize_method: 二值化方法 ("otsu", "adaptive", "fixed")
        deskew: 是否校正倾斜
        remove_borders: 是否去除边框

    Returns:
        预处理后的图片 numpy array
    """
    # 加载图片
    image = load_image(image_path)
    if image is None:
        return None

    original = image.copy()

    # 调整大小（如果图片太大）
    image = resize_image(image)

    # 灰度化
    if grayscale:
        image = grayscale(image)
        logger.debug("灰度化处理完成")

    # 去噪
    if denoise:
        image = denoise(image)
        logger.debug("去噪处理完成")

    # 二值化
    if binarize:
        image = binarize(image, method=binarize_method)
        logger.debug(f"二值化处理完成 (方法: {binarize_method})")

    # 倾斜校正
    if deskew and binarize:
        image = deskew(image)
        logger.debug("倾斜校正完成")

    # 去除边框
    if remove_borders:
        image = remove_borders(image)
        logger.debug("边框去除完成")

    # 保存处理后的图片
    if output_path:
        save_image(image, output_path)
        logger.info(f"预处理后的图片已保存: {output_path}")

    return image


class ImagePreprocessor:
    """图像预处理器类"""

    def __init__(
        self,
        grayscale: bool = True,
        denoise: bool = True,
        binarize: bool = True,
        binarize_method: str = "otsu",
        deskew: bool = True,
        remove_borders: bool = False,
    ):
        """
        初始化预处理器

        Args:
            grayscale: 是否转灰度图
            denoise: 是否去噪
            binarize: 是否二值化
            binarize_method: 二值化方法
            deskew: 是否校正倾斜
            remove_borders: 是否去除边框
        """
        self.grayscale = grayscale
        self.denoise = denoise
        self.binarize = binarize
        self.binarize_method = binarize_method
        self.deskew = deskew
        self.remove_borders = remove_borders

    def preprocess(self, image: np.ndarray) -> np.ndarray:
        """
        预处理单张图片

        Args:
            image: 输入图片 numpy array

        Returns:
            预处理后的图片
        """
        result = image.copy()

        if self.grayscale:
            result = grayscale(result)

        if self.denoise:
            result = denoise(result)

        if self.binarize:
            result = binarize(result, method=self.binarize_method)

        if self.deskew and self.binarize:
            result = deskew(result)

        if self.remove_borders:
            result = remove_borders(result)

        return result

    def preprocess_file(
        self,
        input_path: str,
        output_path: Optional[str] = None
    ) -> Optional[np.ndarray]:
        """
        预处理图片文件

        Args:
            input_path: 输入文件路径
            output_path: 输出文件路径

        Returns:
            预处理后的图片 numpy array
        """
        return preprocess_for_ocr(
            input_path,
            output_path,
            grayscale=self.grayscale,
            denoise=self.denoise,
            binarize=self.binarize,
            binarize_method=self.binarize_method,
            deskew=self.deskew,
            remove_borders=self.remove_borders,
        )


# 预设预处理器配置
PREPROCESSOR_CONFIGS = {
    # 标准配置：适合大多数票据
    "standard": {
        "grayscale": True,
        "denoise": True,
        "binarize": True,
        "binarize_method": "otsu",
        "deskew": True,
        "remove_borders": False,
    },
    # 高对比度配置：适合背景复杂的票据
    "high_contrast": {
        "grayscale": True,
        "denoise": True,
        "binarize": True,
        "binarize_method": "adaptive",
        "deskew": True,
        "remove_borders": False,
    },
    # 轻度处理：保留更多细节
    "light": {
        "grayscale": True,
        "denoise": True,
        "binarize": False,
        "deskew": False,
        "remove_borders": False,
    },
}


def create_preprocessor(config_name: str = "standard") -> ImagePreprocessor:
    """
    创建预处理器实例

    Args:
        config_name: 配置名称 ("standard", "high_contrast", "light")

    Returns:
        ImagePreprocessor 实例
    """
    config = PREPROCESSOR_CONFIGS.get(config_name, PREPROCESSOR_CONFIGS["standard"])
    return ImagePreprocessor(**config)
