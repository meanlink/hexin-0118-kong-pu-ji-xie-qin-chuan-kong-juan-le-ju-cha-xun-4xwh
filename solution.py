"""单文件式交付入口（兼容以 ``solution`` 为模块名的外部校验）。

核心实现位于 :mod:`domain.phrase`；本模块只做门面转发。

- ``solve()``：运行完整故事验收，返回报告字典（``ok`` 表示全部条件满足）。
- ``main()``：命令行打印报告。
"""
from domain.phrase import run_story, main  # noqa: F401


def solve():
    return run_story()


if __name__ == "__main__":
    raise SystemExit(main())
