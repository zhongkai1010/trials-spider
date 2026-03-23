import io
import os
from typing import List, Tuple

import ddddocr
from PIL import Image

# 需要过滤掉的背景颜色（16 进制），统一转为 RGB 三元组
FILTER_HEX_COLORS = ["#E7E4DF", "#4D4948", "#282923", "#434540"]
FILTER_COLORS = {Image.new("RGB", (1, 1), c).getpixel((0, 0)) for c in FILTER_HEX_COLORS}


def remove_background_colors(img: Image.Image) -> Image.Image:
    """
    将小图中指定的背景颜色（FILTER_COLORS）替换为白色，
    以减少背景干扰，只保留非这些颜色的内容。
    """
    rgb = img.convert("RGB")
    pixels = rgb.load()
    width, height = rgb.size

    for y in range(height):
        for x in range(width):
            if pixels[x, y] in FILTER_COLORS:
                pixels[x, y] = (255, 255, 255)

    return rgb


def main() -> None:
    """
    使用 ddddocr 的目标检测功能，打印 `code.jpg` 中每个文字的坐标位置以及识别内容。

    简化逻辑：
    1. 检测阶段直接使用原始彩色图片；
    2. 识别阶段仅按检测框从原图裁剪出小块，不再做额外颜色处理。
    """
    current_dir = os.path.dirname(os.path.abspath(__file__))
    image_path = os.path.join(current_dir, "code.jpg")

    if not os.path.exists(image_path):
        raise FileNotFoundError(f"找不到图片文件: {image_path}")

    with open(image_path, "rb") as f:
        img_bytes = f.read()

    # det=True 启用目标检测，仅输出框
    ocr = ddddocr.DdddOcr(det=True, ocr=False, show_ad=False)

    # detection 返回的通常是一个包含多个框的列表，每个框为 [x1, y1, x2, y2]
    boxes: List[Tuple[int, int, int, int]] = ocr.detection(img_bytes)

    # 打开原始图片，后续基于此按框裁剪
    original_img = Image.open(image_path).convert("RGB")

    # 单独初始化一个仅做分类的 OCR，用于识别每个框内的内容
    # beta=True：使用通用文字模型，提高复杂场景下的识别能力
    cls_ocr = ddddocr.DdddOcr(beta=True, show_ad=False)

    # 限定识别字符范围：这里假设你“预先只知道 4 个字”，放在 known_chars 里
    # TODO: 把下面示例的四个字替换成你真实场景中已知的 4 个字
    known_chars = "下位慷正"
    cls_ocr.set_ranges(known_chars)

    print("检测到的文字位置与内容（beta 模型，字符范围限定为预先已知的 4 个字）：")
    for idx, box in enumerate(boxes, start=1):
        x1, y1, x2, y2 = box
        # 仅从原图裁剪小块，不再对小图做颜色替换
        cropped = original_img.crop((x1, y1, x2, y2))

        buffer = io.BytesIO()
        cropped.save(buffer, format="PNG")
        cropped_bytes = buffer.getvalue()

        text = cls_ocr.classification(cropped_bytes)
        print(f"{idx}: ({x1}, {y1}, {x2}, {y2}) -> {text}")


if __name__ == "__main__":
    main()
