"""A module's use cases, read as one text: commands, queries and the domain rules they apply."""
from pathlib import Path


class UseCases:
    def __init__(self, root, module, prefix=''):
        base = Path(root) / 'services/api/app/modules' / module / 'application'
        self.files = (base / f'{prefix}commands.py', base / f'{prefix}queries.py',
                      *sorted((base.parent / 'domain').glob('*.py')),
                      *sorted(p for p in base.glob('*.py') if p.stem in ('preflight', 'validation')))

    def exists(self):
        return any(f.exists() for f in self.files[:2])

    def read_text(self, *args, **kwargs):
        return ''.join(f.read_text(*args, **kwargs) for f in self.files if f.exists())
