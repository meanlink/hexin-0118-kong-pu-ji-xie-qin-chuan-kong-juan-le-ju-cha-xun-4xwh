"""``domain.phrase_search`` 兼容别名：真实实现位于 :mod:`domain.phrase`。"""
from domain.phrase import *  # noqa: F401,F403
from domain.phrase import (  # noqa: F401
    PhraseLibrary as PhraseSearch,
    search_phrase as search,
)
