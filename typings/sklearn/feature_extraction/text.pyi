from typing import Any, Callable

class CountVectorizer:
    def __init__(
        self,
        *,
        analyzer: str | Callable[[str], list[str]] = "word",
        ngram_range: tuple[int, int] = (1, 1),
        lowercase: bool = True,
        token_pattern: str | None = ...,
        **kwargs: Any,
    ) -> None: ...
    def fit_transform(self, raw_documents: list[str]) -> Any: ...
    def get_feature_names_out(self) -> Any: ...
