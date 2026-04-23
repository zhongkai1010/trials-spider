import re


def classify_name(name: str) -> str:
    """根据名称内容分类。

    规则：
    - cn_pure:  仅中文字符（及标点/空格），不含英文字母、数字和括号
    - eng_pure: 不含中文字符，可包含英文字母、数字、符号、括号
    - cn_eng_mixed: 含中文，同时含英文字母、数字或括号
    - none_lang: 既无中文也无英文字母/数字

    返回值：
    - 'cn_pure':       仅中文，无英文字母、数字、括号
    - 'eng_pure':      无中文，含英文字母/数字/符号
    - 'cn_eng_mixed':  含中文，同时含英文字母、数字或括号
    - 'none_lang':     既无中文也无英文字母/数字，仅特殊符号/空格

    示例：
    - "北京协和医院"           -> "cn_pure"
    - "北京协和医院（分院）"   -> "cn_eng_mixed"  (含括号)
    - "北京第3人民医院"        -> "cn_eng_mixed"  (含数字)
    - "北京ABC医院"            -> "cn_eng_mixed"  (含英文字母)
    - "Beijing Hospital"      -> "eng_pure"
    - "Hospital(A)"           -> "eng_pure"       (无中文，含英文)
    - "Room 301"              -> "eng_pure"       (无中文，含英文和数字)
    - "---"                   -> "none_lang"
    """
    if not name:
        return "none_lang"

    # 判断是否包含中文字符（Unicode范围：\u4e00-\u9fff）
    has_chinese = bool(re.search(r"[\u4e00-\u9fff]", name))
    # 判断是否包含英文字母或数字
    has_alpha_or_digit = bool(re.search(r"[a-zA-Z0-9]", name))
    # 判断是否包含括号（半角/全角）
    has_parens = bool(re.search(r"[()\uff08\uff09]", name))

    if has_chinese:
        # 含中文 + 英文字母/数字/括号 -> cn_eng_mixed
        if has_alpha_or_digit or has_parens:
            return "cn_eng_mixed"
        return "cn_pure"
    # 无中文，有英文字母或数字 -> eng_pure
    if has_alpha_or_digit:
        return "eng_pure"
    return "none_lang"
