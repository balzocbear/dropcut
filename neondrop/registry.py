"""A tiny plugin registry shared by backgrounds, logo effects and screen effects.

Every module of the package (except ``base`` and names starting with ``_``) is
imported automatically, so adding an effect is just: drop a file in the folder
and decorate the class with ``@REGISTRY.register``. Third-party packages can add
their own through an entry point group (e.g. ``neondrop.backgrounds``).
"""

from __future__ import annotations

import importlib
import pkgutil
import warnings
from importlib.metadata import entry_points
from typing import Generic, TypeVar

T = TypeVar("T")


def normalize(name: str) -> str:
    return name.strip().lower().replace("_", "-").replace(" ", "-")


class Registry(Generic[T]):
    def __init__(self, package: str, kind: str, entry_point_group: str):
        self.package = package
        self.kind = kind
        self.entry_point_group = entry_point_group
        self._items: dict[str, type[T]] = {}
        self._loaded = False

    def register(self, cls: type[T]) -> type[T]:
        name = getattr(cls, "name", "")
        if not name:
            raise ValueError(f"{cls.__name__} needs a `name` attribute")
        self._items[normalize(name)] = cls
        return cls

    def _load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        pkg = importlib.import_module(self.package)
        for mod in sorted(m.name for m in pkgutil.iter_modules(pkg.__path__)):
            if mod == "base" or mod.startswith("_"):
                continue
            importlib.import_module(f"{self.package}.{mod}")
        for ep in entry_points(group=self.entry_point_group):
            try:
                cls = ep.load()
                if normalize(cls.name) not in self._items:
                    self.register(cls)
            except Exception as exc:  # a broken plugin must not break neondrop
                warnings.warn(f"Could not load {self.kind} plugin {ep.name!r}: {exc}", stacklevel=2)

    def available(self) -> dict[str, type[T]]:
        self._load()
        return dict(sorted(self._items.items()))

    def get(self, name: str) -> type[T]:
        items = self.available()
        key = normalize(name)
        if key not in items:
            raise KeyError(f"Unknown {self.kind} {name!r}. Available: {', '.join(items)}")
        return items[key]

    def parse_list(self, value: str | list[str] | tuple[str, ...] | None) -> list[str]:
        """'a, b' or ['a', 'b'] -> ['a', 'b'], validated. Empty / 'none' -> []."""
        if value is None:
            return []
        parts = value.split(",") if isinstance(value, str) else list(value)
        out = [normalize(p) for p in parts if p and p.strip()]
        if out in (["none"], ["off"]):
            return []
        for p in out:
            self.get(p)  # raises a clear KeyError on a typo
        return out
