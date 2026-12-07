"""Screens. (Named 'views', not 'pages', so Streamlit does not treat the
folder as its automatic multipage directory.)"""

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Page:
    label: str
    icon: str
    render: Callable
    role: str  # "CUSTOMER" or "ADMIN" - checked before rendering
