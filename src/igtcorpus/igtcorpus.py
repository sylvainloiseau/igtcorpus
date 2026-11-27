"""Draft abstract interface for a corpus (work in progress, not used yet)."""

from __future__ import annotations

from abc import ABC, abstractmethod


class IGTCorpus(ABC):
    @abstractmethod
    def object_languages(self) -> list[str]:
        pass

    @abstractmethod
    def meta_languages(self) -> list[str]:
        pass

    @abstractmethod
    def get_fields(self, level) -> list[tuple[str, str]]:
        pass

    @abstractmethod
    def get_forms(self, level, field) -> list[str]:
        pass

    @abstractmethod
    def get_distinct_forms(self, level, field) -> list[str]:
        pass

    @abstractmethod
    def get_unit_by_index(self, level, index) -> IGTCorpus:
        pass

    @abstractmethod
    def get_unit_by_id(self, level, unit_id) -> IGTCorpus:
        pass
