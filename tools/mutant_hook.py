"""The pytest plugin a mutation run (tools/mutants.py) loads into each test
run (`-p mutant_hook`): with MUTANT_MODULE and MUTANT_SITE set, the module
of that dotted name is imported with that one change made, in memory. The
file on disk is never changed, so mutants run side by side."""

from __future__ import annotations

import importlib.abc
import importlib.machinery
import importlib.util
import os
import sys
from collections.abc import Sequence
from types import CodeType, ModuleType

import mutants
from mutants import MODULE_ENV, SITE_ENV


class _Loader(importlib.machinery.SourceFileLoader):
    def __init__(self, name: str, path: str, index: int) -> None:
        super().__init__(name, path)
        self.index = index

    def get_code(self, fullname: str) -> CodeType:
        source = self.get_data(self.path).decode("utf-8")
        return mutants.compiled(source, self.index, self.path)


class Finder(importlib.abc.MetaPathFinder):
    """Finds module `name` where the import system would, and loads it with
    change `index` made."""

    def __init__(self, name: str, index: int) -> None:
        self.name, self.index = name, index

    def find_spec(
        self,
        fullname: str,
        path: Sequence[str] | None,
        target: ModuleType | None = None,
    ) -> importlib.machinery.ModuleSpec | None:
        if fullname != self.name:
            return None
        found = importlib.machinery.PathFinder.find_spec(fullname, path)
        if found is None or found.origin is None:
            return None
        loader = _Loader(fullname, found.origin, self.index)
        return importlib.util.spec_from_file_location(
            fullname, found.origin, loader=loader
        )


if (name := os.environ.get(MODULE_ENV)) and (site := os.environ.get(SITE_ENV)):
    sys.meta_path.insert(0, Finder(name, int(site)))
