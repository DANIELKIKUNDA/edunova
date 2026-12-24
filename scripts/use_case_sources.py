"""A module's use cases, read as one text: its command side and its query side."""
from pathlib import Path


class UseCases:
    def __init__(self, root, module, prefix=''):
        base = Path(root) / 'services/api/app/modules' / module / 'application'
        self.files = (base / f'{prefix}commands.py', base / f'{prefix}queries.py')

    def exists(self):
        return any(f.exists() for f in self.files)

    def read_text(self, *args, **kwargs):
        return ''.join(f.read_text(*args, **kwargs) for f in self.files if f.exists())
