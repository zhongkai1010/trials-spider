"""CDE 文件合并 run 模块

提供 run 入口及主流程逻辑：
1. 加载配置和初始化
2. 获取所有文件
3. 合并文件
4. 结果汇总和统计

该模块负责协调整个文件合并流程，包括配置加载、文件复制和结果统计。
"""

import shutil
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict, List

from tqdm import tqdm

from constants import APP_NAME
from utils.config import load_merge_config


def _get_all_html_files(merge_dir: Path) -> List[Path]:
    """获取合并目录下所有子文件夹中的 HTML 文件
    
    Args:
        merge_dir: 合并目录路径
        
    Returns:
        所有 HTML 文件的路径列表，按子文件夹名称（日期）升序排序
    """
    html_files: List[Path] = []
    
    if not merge_dir.exists() or not merge_dir.is_dir():
        return html_files
    
    # 获取所有子文件夹，按名称升序排序
    subdirs = sorted([d for d in merge_dir.iterdir() if d.is_dir()])
    
    for subdir in subdirs:
        # 获取子文件夹中的所有 HTML 文件，按文件名排序
        html_files_in_subdir = sorted(subdir.glob("*.html"))
        html_files.extend(html_files_in_subdir)
    
    return html_files


def _run(logger: Any, config: ConfigParser) -> Dict[str, Any]:
    """CDE 文件合并主流程

    执行流程：
    1. 加载配置和初始化
    2. 获取所有文件
    3. 合并文件
    4. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    cfg = load_merge_config(config)
    merge_dir = cfg.get("merge_dir")
    target_dir = cfg.get("target_dir")

    if not merge_dir:
        logger.error("  合并目录未配置")
        return {
            "ok": False,
            "total": 0,
            "inserted": 0,
            "skipped": 0,
            "error": 0,
        }
    
    if not target_dir:
        logger.error("  目标目录未配置")
        return {
            "ok": False,
            "total": 0,
            "inserted": 0,
            "skipped": 0,
            "error": 0,
        }

    # 记录配置信息
    logger.info("  合并目录: %s", merge_dir)
    logger.info("  目标目录: %s", target_dir)
    
    # 检查合并目录是否存在
    if not merge_dir.exists():
        logger.error("  合并目录不存在: %s", merge_dir)
        return {
            "ok": False,
            "total": 0,
            "inserted": 0,
            "skipped": 0,
            "error": 0,
        }
    
    # 创建目标目录（如果不存在）
    target_dir.mkdir(parents=True, exist_ok=True)
    logger.info("-" * 60)

    # 步骤2: 获取所有文件
    logger.info("步骤2: 获取所有文件")

    html_files = _get_all_html_files(merge_dir)
    total_files = len(html_files)
    
    if total_files == 0:
        logger.warning("  未找到任何 HTML 文件")
        return {
            "ok": True,
            "total": 0,
            "inserted": 0,
            "skipped": 0,
            "error": 0,
        }
    
    logger.info("  找到 %d 个 HTML 文件", total_files)
    logger.info("-" * 60)

    # 步骤3: 合并文件
    logger.info("步骤3: 合并文件")

    inserted_count = 0
    skipped_count = 0
    error_count = 0
    
    # 使用进度条显示迁移进度
    pbar = tqdm(
        total=total_files,
        desc=f"{APP_NAME}[文件合并]",
        unit="个",
        ncols=120,
        leave=True,
    )
    
    try:
        for html_file in html_files:
            try:
                # 构建目标文件路径
                target_file = target_dir / html_file.name
                
                # 如果目标文件已存在，则跳过
                if target_file.exists():
                    skipped_count += 1
                    pbar.set_postfix(文件=html_file.name[:30], 状态="已跳过")
                else:
                    # 复制文件到目标目录
                    shutil.copy2(html_file, target_file)
                    inserted_count += 1
                    pbar.set_postfix(文件=html_file.name[:30], 状态="已迁移")
            except Exception as e:
                error_count += 1
                logger.warning("  迁移文件失败: %s, 错误: %s", html_file, e)
                pbar.set_postfix(文件=html_file.name[:30], 状态="错误")
            finally:
                pbar.update(1)
    finally:
        pbar.close()
    
    logger.info("-" * 60)

    # 步骤4: 结果汇总和统计
    logger.info("步骤4: 结果汇总和统计")
    logger.info("  合并文件数: %d", inserted_count)
    logger.info("  跳过文件数: %d", skipped_count)
    logger.info("  错误文件数: %d", error_count)

    return {
        "ok": True,
        "total": total_files,
        "inserted": inserted_count,
        "skipped": skipped_count,
        "error": error_count,
    }


def run(logger: Any, config: ConfigParser) -> Dict[str, Any]:
    """CDE 文件合并 run 入口函数

    协调整个文件合并流程，包括：
    1. 记录任务开始日志
    2. 调用主流程执行文件合并任务
    3. 记录任务结束日志
    4. 返回执行结果

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # 获取任务名称
    task_name = config.get("merge", "name", fallback="文件合并")
    app_name = f"{APP_NAME}-{task_name}"

    # 记录任务开始日志
    logger.info(f"[{app_name}] 开始执行")
    logger.info("-" * 60)

    result = _run(logger, config)

    # 记录任务结束日志
    logger.info("-" * 60)
    logger.info(f"[{app_name}] 结束执行")

    return result
