import json
from datetime import datetime, timezone
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from analysis import Request, Session, chain_requests
from measurement import measurement_metadata, record_failure
import generate


class MeasurementTest(unittest.TestCase):
    def test_render_only_keeps_measurement_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'data/result.json'
            path.parent.mkdir()
            path.write_text(json.dumps({'snapshot': {'measurement': {
                'completed_at': '2026-11-01T00:00:00+00:00'}}}))
            before = path.read_bytes()
            args = SimpleNamespace(profile='fixture', harness=None, render_only=True,
                                   output_dir=None, site_dir=root / 'site')
            with mock.patch.object(generate, 'ROOT', root), \
                    mock.patch.object(generate, 'parse_args', return_value=args), \
                    mock.patch.object(generate, 'load_profile', return_value=SimpleNamespace(data_dir='data')), \
                    mock.patch.object(generate, 'profile_names', return_value=['fixture']), \
                    mock.patch.object(generate, 'write_site') as render:
                generate.main()
            render.assert_called_once()
            self.assertEqual(path.read_bytes(), before)

    def test_baseline_new_sampling_rebuild_and_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'result.json'
            now = datetime(2026, 11, 16, tzinfo=timezone.utc)
            sessions = [Session([Request(10, 1, 1, 2, observed_at=100)])]
            baseline = measurement_metadata(sessions, [], path, now=now)
            self.assertIsNone(baseline['completed_at'])
            self.assertEqual(baseline['missing_reason'], 'baseline_unknown')
            def store(meta):
                path.write_text(json.dumps({'snapshot': {'measurement': meta}, 'value': 123}))
            store(baseline)
            sessions[0].requests.append(Request(20, 1, 1, 2, observed_at=200))
            reused = measurement_metadata(sessions, [], path, reuse_samples=True, now=now)
            self.assertIsNone(reused['completed_at'])
            fresh = measurement_metadata(sessions, [], path, now=now)
            self.assertEqual(fresh['mode'], 'new_sampling')
            self.assertEqual(fresh['completed_at'], now.isoformat())
            store(fresh)
            rebuilt = measurement_metadata(sessions, [], path, now=datetime(2026, 11, 17, tzinfo=timezone.utc))
            self.assertEqual(rebuilt['completed_at'], fresh['completed_at'])
            self.assertEqual(rebuilt['mode'], 'rebuild')
            record_failure(path, 'FitError')
            data = json.loads(path.read_text())
            self.assertEqual(data['value'], 123)
            self.assertEqual(data['snapshot']['measurement']['completed_at'], fresh['completed_at'])
            self.assertEqual(data['snapshot']['measurement']['result'], 'failure')

    def test_missing_timestamps_and_chain(self):
        with tempfile.TemporaryDirectory() as directory:
            meta = measurement_metadata([Session([Request(10, 1, 1, 2)])], [], Path(directory) / 'result.json')
            self.assertIsNone(meta['observed_through'])
            self.assertEqual(meta['missing_reason'], 'request_timestamps_missing')
        requests = [Request(10, 1, 1, 2, observed_at=100), Request(5, 1, 1, 2, observed_at=200)]
        self.assertEqual([r.observed_at for r in chain_requests(requests, [1])], [100, 200])
