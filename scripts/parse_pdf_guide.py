#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
药物临床试验登记填写指南 PDF 解析脚本

使用 PyPDF2 解析 PDF 文件内容并输出到文本文件或控制台
"""

import sys
from pathlib import Path

try:
    import PyPDF2
except ImportError:
    print("错误: 未安装 PyPDF2 库")
    print("请运行: pip install PyPDF2")
    sys.exit(1)


def extract_text_from_pdf(pdf_path: str, output_path: str = None) -> str:
    """
    从 PDF 文件中提取文本内容
    
    Args:
        pdf_path: PDF 文件路径
        output_path: 输出文本文件路径（可选）
    
    Returns:
        提取的文本内容
    """
    pdf_path = Path(pdf_path)
    
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF 文件不存在: {pdf_path}")
    
    print(f"正在读取 PDF 文件: {pdf_path}")
    
    text_content = []
    
    try:
        with open(pdf_path, 'rb') as file:
            pdf_reader = PyPDF2.PdfReader(file)
            total_pages = len(pdf_reader.pages)
            
            print(f"PDF 总页数: {total_pages}")
            print("开始提取文本内容...")
            
            for page_num, page in enumerate(pdf_reader.pages, start=1):
                try:
                    text = page.extract_text()
                    if text.strip():
                        text_content.append(f"\n{'='*60}\n")
                        text_content.append(f"第 {page_num} 页\n")
                        text_content.append(f"{'='*60}\n\n")
                        text_content.append(text)
                        text_content.append("\n")
                except Exception as e:
                    print(f"警告: 提取第 {page_num} 页时出错: {e}")
                    continue
            
            full_text = "".join(text_content)
            
            # 如果指定了输出路径，保存到文件
            if output_path:
                output_path = Path(output_path)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                
                with open(output_path, 'w', encoding='utf-8') as f:
                    f.write(full_text)
                
                print(f"\n文本内容已保存到: {output_path}")
                print(f"文件大小: {output_path.stat().st_size / 1024:.2f} KB")
            
            return full_text
            
    except Exception as e:
        print(f"错误: 读取 PDF 文件时出错: {e}")
        raise


def extract_metadata_from_pdf(pdf_path: str) -> dict:
    """
    提取 PDF 文件的元数据信息
    
    Args:
        pdf_path: PDF 文件路径
    
    Returns:
        包含元数据的字典
    """
    pdf_path = Path(pdf_path)
    
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF 文件不存在: {pdf_path}")
    
    metadata = {}
    
    try:
        with open(pdf_path, 'rb') as file:
            pdf_reader = PyPDF2.PdfReader(file)
            
            # 基本信息
            metadata['总页数'] = len(pdf_reader.pages)
            metadata['文件大小'] = f"{pdf_path.stat().st_size / 1024:.2f} KB"
            
            # PDF 元数据
            if pdf_reader.metadata:
                metadata['标题'] = pdf_reader.metadata.get('/Title', '未知')
                metadata['作者'] = pdf_reader.metadata.get('/Author', '未知')
                metadata['主题'] = pdf_reader.metadata.get('/Subject', '未知')
                metadata['创建者'] = pdf_reader.metadata.get('/Creator', '未知')
                metadata['制作工具'] = pdf_reader.metadata.get('/Producer', '未知')
                metadata['创建日期'] = pdf_reader.metadata.get('/CreationDate', '未知')
                metadata['修改日期'] = pdf_reader.metadata.get('/ModDate', '未知')
            
            # 是否加密
            metadata['是否加密'] = pdf_reader.is_encrypted
            
    except Exception as e:
        print(f"错误: 读取 PDF 元数据时出错: {e}")
        raise
    
    return metadata


def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="药物临床试验登记填写指南 PDF 解析脚本",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 提取文本并输出到控制台
  python scripts/parse_pdf_guide.py

  # 提取文本并保存到文件
  python scripts/parse_pdf_guide.py --output docs/guide_text.txt

  # 只显示元数据信息
  python scripts/parse_pdf_guide.py --metadata-only

  # 指定 PDF 文件路径
  python scripts/parse_pdf_guide.py --pdf-path docs/custom.pdf
        """
    )
    
    parser.add_argument(
        '--pdf-path',
        type=str,
        default='docs/药物临床试验登记填写指南(V2.0版).pdf',
        help='PDF 文件路径（默认: docs/药物临床试验登记填写指南(V2.0版).pdf）'
    )
    
    parser.add_argument(
        '--output',
        '-o',
        type=str,
        default=None,
        help='输出文本文件路径（如果不指定，则输出到控制台）'
    )
    
    parser.add_argument(
        '--metadata-only',
        action='store_true',
        help='只显示 PDF 元数据信息，不提取文本内容'
    )
    
    parser.add_argument(
        '--no-console',
        action='store_true',
        help='不输出到控制台（仅保存到文件）'
    )
    
    args = parser.parse_args()
    
    # 确保 PDF 路径是绝对路径
    pdf_path = Path(args.pdf_path)
    if not pdf_path.is_absolute():
        # 相对于项目根目录
        project_root = Path(__file__).parent.parent
        pdf_path = project_root / pdf_path
    
    print("=" * 60)
    print("PDF 解析脚本")
    print("=" * 60)
    print()
    
    # 显示元数据
    try:
        metadata = extract_metadata_from_pdf(str(pdf_path))
        print("PDF 元数据信息:")
        print("-" * 60)
        for key, value in metadata.items():
            print(f"  {key}: {value}")
        print()
    except Exception as e:
        print(f"警告: 无法读取元数据: {e}")
        print()
    
    # 如果只显示元数据，则退出
    if args.metadata_only:
        return
    
    # 提取文本内容
    try:
        text = extract_text_from_pdf(str(pdf_path), args.output)
        
        # 输出到控制台（如果未指定 --no-console）
        if not args.no_console and not args.output:
            print("\n" + "=" * 60)
            print("提取的文本内容:")
            print("=" * 60)
            print(text[:2000])  # 只显示前 2000 个字符
            if len(text) > 2000:
                print(f"\n... (共 {len(text)} 个字符，使用 --output 参数保存完整内容)")
        elif not args.no_console and args.output:
            print(f"\n文本内容已保存到文件，共 {len(text)} 个字符")
        
        print("\n" + "=" * 60)
        print("✅ 解析完成！")
        print("=" * 60)
        
    except Exception as e:
        print(f"\n❌ 解析失败: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()

