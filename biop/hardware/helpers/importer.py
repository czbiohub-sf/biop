import importlib.util
import sys

from pathlib import Path


def import_module(filepath: str | Path, class_name: str = None):
    """Import module (and optionally, a class) from a dynamically defined path"""

    # Add module's parent dir to path, in case of relative imports for child modules
    parent_dir = Path(filepath).parent
    if parent_dir not in sys.path:
        sys.path.insert(0, str(parent_dir))

    # Automatically extract module name
    module_name = Path(filepath).stem

    spec = importlib.util.spec_from_file_location(module_name, filepath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    if class_name is not None:
        return module, getattr(module, class_name)
    else:
        return module
