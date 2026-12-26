"""验证数据库恢复、已有笔记版升级和个人资料保护。测试仅操作临时目录。"""
from contextlib import closing, redirect_stdout
import gzip
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import run
import bundled_data as bundle


def record(data):
    return {'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


class BundleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.base = Path(self.tmp)
        self.db = self.base / 'data'
        self.pack = self.base / 'database'
        self.db.mkdir()
        self.pack.mkdir()
        self.enterContext(patch.object(run, 'ROOT', self.base))
        self.enterContext(patch.object(bundle, 'PART_BYTES', 7000))
        self.raw = {}
        self.spec = {'version': 1, 'files': {}}
        for name in bundle.FILES:
            path = self.base / name
            self.sample(path, 'reference')
            data = path.read_bytes()
            self.raw[name] = data
            parts = []
            for i, offset in enumerate(range(0, len(data), bundle.PART_BYTES), 1):
                part = f'{name}.part{i:03d}.gz'
                compressed = gzip.compress(data[offset:offset + bundle.PART_BYTES], mtime=0)
                (self.pack / part).write_bytes(compressed)
                parts.append(dict(record(compressed), name=part))
            self.spec['files'][name] = dict(record(data), parts=parts)
        self.save_spec()

    def save_spec(self):
        (self.pack / 'manifest.json').write_text(json.dumps(self.spec), encoding='utf8')

    def sample(self, path, edition):
        with closing(sqlite3.connect(path)) as db:
            db.executescript('CREATE TABLE meta(key,value); CREATE TABLE pages(n); CREATE TABLE parts(n);')
            db.executemany('insert into meta values(?,?)', [
                ('edition', edition), ('schema', 'textbooks-1'),
                ('fingerprint', run.FINGERPRINT), ('encoder', run.FINGERPRINT)])
            if edition != 'study':
                db.execute('INSERT INTO pages VALUES(1)')
            db.commit()

    def restore(self):
        with redirect_stdout(io.StringIO()):
            run.restore_bundled()

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.db.iterdir()}

    def test_restore_and_repeat(self):
        self.restore()
        self.assertEqual(self.snapshot(), self.raw)
        with patch.object(bundle, 'unpack', side_effect=AssertionError('不应再次解压')):
            self.restore()

    def test_upgrade_preserves_local_material(self):
        for name in bundle.FILES[:2]:
            self.sample(self.db / name, 'study')
        self.sample(self.db / 'textbooks.sqlite3', 'local')
        (self.db / 'local.txt').write_text('test', encoding='utf8')
        before = self.snapshot()
        self.restore()
        self.assertEqual(self.snapshot(), dict(self.raw, **{
            'textbooks.sqlite3': before['textbooks.sqlite3'], 'local.txt': before['local.txt']}))

    def test_do_not_replace_custom_course(self):
        self.sample(self.db / 'vlsi.sqlite3', 'own')
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, '保留原文件'):
            self.restore()
        self.assertEqual(self.snapshot(), before)

    def test_upgrade_only_an_unmodified_release(self):
        self.restore()
        name = 'solutions.sqlite3'
        dest = self.db / name
        previous = self.raw[name] + b'previous'
        with patch.dict(bundle.PREVIOUS_RELEASES, {name: (record(previous),)}):
            for changed, journal in ((previous[:-1] + b'!', False), (previous, True)):
                dest.write_bytes(changed)
                if journal:
                    wal = self.db / (name + '-wal')
                    wal.write_bytes(b'pending')
                before = self.snapshot()
                with self.assertRaisesRegex(ValueError, '保留原文件'):
                    self.restore()
                self.assertEqual(self.snapshot(), before)
                if journal:
                    wal.unlink()
            dest.write_bytes(previous)
            with self.assertRaisesRegex(ValueError, '已有私人库'):
                run.replace_indexes({name: self.base / name})
            self.restore()
            self.assertEqual(self.snapshot(), self.raw)

    def test_damage_and_missing_files_leave_data_untouched(self):
        self.sample(self.db / 'vlsi.sqlite3', 'study')
        before = self.snapshot()
        part = self.spec['files']['textbooks.sqlite3']['parts'][-1]
        path = self.pack / part['name']
        path.write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError, '分卷缺失或损坏'):
            self.restore()
        path.unlink()
        with self.assertRaisesRegex(ValueError, '分卷缺失或损坏'):
            self.restore()
        self.assertEqual(self.snapshot(), before)

    def test_check_final_digest_and_volume_names(self):
        entry = self.spec['files']['solutions.sqlite3']
        entry['sha256'] = '0' * 64
        self.save_spec()
        with self.assertRaisesRegex(ValueError, '整库校验失败'):
            self.restore()
        entry['parts'][0]['name'] = '../escape.gz'
        self.save_spec()
        with self.assertRaisesRegex(ValueError, '分卷描述不符'):
            self.restore()
        self.assertEqual(self.snapshot(), {})


if __name__ == '__main__':
    unittest.main()
