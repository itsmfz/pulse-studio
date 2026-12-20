"""Track the most recent import without modifying source audio files."""
import json
import os
import tempfile
import shutil
import uuid
from pathlib import Path


class ImportReport:
    def __init__(self, root):
        self.path = Path(root) / 'import-report.json'
        self.items = []
        self.load_error = None
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding='utf8'))
                if data.get('version') != 1 or not isinstance(data.get('items'), list):
                    raise ValueError('Unsupported import report')
                for item in data['items']:
                    if not isinstance(item,dict) or not isinstance(item.get('path'),str) or item.get('status') not in ('pending','analyzing','ready','review','failed','cancelled'):
                        raise ValueError('Invalid import report item')
                self.items = data['items']
                # An interrupted scan may be safely retried on the next launch.
                for item in self.items:
                    if item['status'] in ('pending', 'analyzing'):
                        item.update(status='cancelled', reason='Import interrupted before completion')
            except (ValueError, TypeError, OSError, AttributeError) as exc:
                self.load_error = str(exc)

    def save(self):
        with tempfile.NamedTemporaryFile('w', dir=self.path.parent, encoding='utf8', delete=False) as fp:
            temp = fp.name
            try:
                json.dump(dict(version=1, items=self.items), fp, ensure_ascii=False)
            except Exception:
                fp.close()
                os.unlink(temp)
                raise
        try:
            os.replace(temp, self.path)
        except Exception:
            os.unlink(temp)
            raise

    def start(self, paths):
        if self.load_error and self.path.exists():
            backup = self.path.with_name('import-report-recovery-' + uuid.uuid4().hex + '.json')
            shutil.copy2(self.path, backup)
            self.load_error = None
        self.items = [dict(path=str(p), status='pending', reason='') for p in paths]
        self.save()

    def append(self, paths):
        self.items.extend(dict(path=str(p), status='pending', reason='') for p in paths)
        self.save()

    def set_status(self, path, status, reason=''):
        path = str(path)
        item = next((x for x in reversed(self.items) if x['path'] == path and x['status'] in ('pending', 'analyzing')), None)
        if item is None:
            raise ValueError('Import item is no longer pending')
        item.update(status=status, reason=str(reason)[:1000])
        self.save()

    def retry_paths(self, indices):
        result = []
        if not indices or len(set(indices)) != len(indices):
            raise ValueError('Choose one or more distinct report items')
        for index in indices:
            if not isinstance(index, int) or not 0 <= index < len(self.items):
                raise ValueError('Invalid import report item')
            item = self.items[index]
            if item['status'] not in ('failed', 'cancelled'):
                raise ValueError('Only skipped or cancelled files can be retried')
            result.append(Path(item['path']))
        return result

    def requeue(self, indices):
        paths = self.retry_paths(indices)
        before = [self.items[i].copy() for i in indices]
        for i in indices:
            self.items[i].update(status='pending', reason='')
        try:
            self.save()
        except Exception:
            for i, item in zip(indices, before):
                self.items[i] = item
            raise
        return paths
