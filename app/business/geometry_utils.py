"""
Legacy geometry_utils module.

This file is kept for backward compatibility.
All functionality has been moved to the `app.business.geometry` package.
Please import from `app.business.geometry` instead.
"""

from app.business.geometry import *

# Explicitly re-export for clarity (optional, but good for IDEs if wildcard is ambiguous)
# But wildcard is sufficient given strictly defined __all__ in the source package.
