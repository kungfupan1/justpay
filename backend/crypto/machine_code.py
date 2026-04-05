"""
机器码处理模块
"""


def parse_machine_code(display_code: str) -> str:
    """
    解析格式化的机器码

    参数: ABCD-1234-EFGH-5678 格式
    返回: ABCD1234EFGH5678（16字符）
    """
    return display_code.replace('-', '').upper()[:16]


def format_machine_code(raw_code: str) -> str:
    """
    格式化机器码用于显示

    参数: ABCD1234EFGH5678
    返回: ABCD-1234-EFGH-5678
    """
    clean = raw_code.replace('-', '').upper()
    if len(clean) < 16:
        clean = clean.ljust(16, '0')
    clean = clean[:16]
    return '-'.join([clean[i:i+4] for i in range(0, 16, 4)])
