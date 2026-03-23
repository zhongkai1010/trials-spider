import io
import os

import ddddocr
from PIL import Image, ImageFilter, ImageOps


def preprocess_image(image_path: str, save_preview: bool = True) -> bytes:
    """
    预处理验证码图片：
    1. 打开 PNG（支持透明通道）；
    2. 去掉透明层，填充为白底；
    3. 自动裁剪到非透明区域（只保留文字范围）；
    4. 转成 RGB 并导出为 PNG 字节。
    """
    img = Image.open(image_path)

    # 统一转为 RGBA，方便拿到 alpha 通道
    if img.mode != "RGBA":
        img = img.convert("RGBA")

    # 根据 alpha 通道裁剪出“有内容”的区域，进一步缩小范围
    alpha = img.split()[-1]
    bbox = alpha.getbbox()
    if bbox:
        img = img.crop(bbox)

    # 创建白色背景，去掉透明层
    bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
    bg.paste(img, mask=img.split()[-1])  # 用原图的 alpha 做遮罩

    # 转为灰度
    gray_img = bg.convert("L")

    # 自动拉伸对比度，让前景和背景差异更明显
    gray_img = ImageOps.autocontrast(gray_img)

    # 中值滤波，去除一些孤立的小噪点
    gray_img = gray_img.filter(ImageFilter.MedianFilter(size=1))

    # 手动阈值，可按需要微调（0-255，越小越“黑”）
    threshold = 180
    bw_img = gray_img.point(lambda x: 0 if x < threshold else 255, mode="1")

    # 为了兼容 ddddocr，将二值图再转回 RGB
    rgb_img = bw_img.convert("RGB")

    # 可选：把预处理后的图片保存到当前目录，方便人工查看效果
    if save_preview:
        preview_path = os.path.join(os.path.dirname(image_path), "font_preprocessed.png")
        rgb_img.save(preview_path)

    # 写入内存字节，供 OCR 使用
    buffer = io.BytesIO()
    rgb_img.save(buffer, format="PNG")
    return buffer.getvalue()


def main() -> None:
    """
    使用 ddddocr 对 `font.png` 中的文字进行识别并打印结果。

    假设图片中只有中文字符，通过预处理（白底 + 去透明 + 裁剪内容区域）
    提高模型对中文验证码的识别效果。
    """
    current_dir = os.path.dirname(os.path.abspath(__file__))
    image_path = os.path.join(current_dir, "font.png")

    if not os.path.exists(image_path):
        raise FileNotFoundError(f"找不到图片文件: {image_path}")

    img_bytes = preprocess_image(image_path, save_preview=True)

    # beta=True 使用通用文字模型，对中文大字通常更友好
    ocr = ddddocr.DdddOcr(beta=True, show_ad=False)
    text = ocr.classification(img_bytes)

    print("识别结果：")
    print(text)


if __name__ == "__main__":
    main()
