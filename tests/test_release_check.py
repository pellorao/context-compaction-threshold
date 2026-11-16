import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('check_release', ROOT / 'tools/check_release.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class ReleaseTest(unittest.TestCase):
    def test_build_failure_reason_and_no_deploy_after_failed_build(self):
        with mock.patch.object(release.subprocess, 'run', side_effect=release.subprocess.CalledProcessError(1, [])):
            with self.assertRaisesRegex(release.CheckFailure, 'unit_tests:exit_1'):
                release.build(ROOT, ROOT / 'artifacts')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ('src', 'tests', 'config', 'data', 'tools'):
                (root / name).mkdir()
            log = root / 'checks.jsonl'
            args = ['check_release', '--commit', 'a'*40, '--log', str(log),
                    '--base-url', 'https://example.invalid', '--attempts', '1']
            with mock.patch.object(release, 'ROOT', root), \
                    mock.patch.object(release.sys, 'argv', args), \
                    mock.patch.object(release.subprocess, 'check_output', side_effect=['a'*40, '']), \
                    mock.patch.object(release, 'build', side_effect=release.CheckFailure('render:exit_1')), \
                    mock.patch.object(release, 'compare_pages') as deploy:
                self.assertEqual(release.main(), 1)
            deploy.assert_not_called()
            self.assertEqual(json.loads(log.read_text())['failure_reason'], 'render:exit_1')

    def test_compare_all_pages_and_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            site = Path(directory)
            for name in ('index.html', 'profile.html'):
                (site / name).write_bytes(name.encode())
            seen = []
            def fetch(url, timeout):
                seen.append(url)
                return ('index.html' if url.endswith('/') else 'profile.html').encode()
            release.compare_pages(site, 'https://example.invalid', 1, fetch)
            self.assertEqual(len(seen), 2)
            with self.assertRaisesRegex(ValueError, 'content_mismatch'):
                release.compare_pages(site, 'https://example.invalid', 1, lambda *_: b'old')

    def test_retry_timeout_then_success_and_exhaustion(self):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / 'check.jsonl'
            calls = []
            def action():
                calls.append(1)
                if len(calls) == 1:
                    raise TimeoutError('private detail')
            self.assertTrue(release.attempts('deploy', 'a'*40, log, action, 3, 0, sleep=lambda _: None))
            rows = [json.loads(line) for line in log.read_text().splitlines()]
            self.assertEqual([r['attempt'] for r in rows], [1, 2])
            self.assertEqual([r['result'] for r in rows], ['failure', 'success'])
            self.assertNotIn('private detail', log.read_text())
            self.assertFalse(release.attempts('build', 'b'*40, log,
                lambda: (_ for _ in ()).throw(RuntimeError()), 2, 0, sleep=lambda _: None))
            self.assertEqual(len(log.read_text().splitlines()), 4)
