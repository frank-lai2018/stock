from contextlib import redirect_stderr
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import decision
from app.services.decision import research_jobs as jobs, research_results


class ResearchJobsTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.local = Path(self.folder.name) / 'jobs'
        self.target = Path(self.folder.name) / 'report.json'
        self.target.write_text('original report', encoding='utf-8')
        jobs._processes.clear()
        self.addCleanup(jobs._processes.clear)

    def seed(self, fingerprint='version', pid=None):
        state = dict(status='running', job_id='test', pid=pid or os.getpid(), fingerprint=fingerprint,
                     started_at=jobs.stamp(), finished_at=None, stage='loading', message='preparing')
        jobs._write(self.local, state)
        return state

    def result(self, path, fingerprint='version'):
        path.write_text(json.dumps({'status':'in_sample','fingerprint':fingerprint,
                                    'computed_at':jobs.stamp(),'variants':[{'name':'test'}]}), encoding='utf-8')

    def test_get_status_does_not_create_files_or_launch_work(self):
        with patch.object(jobs.subprocess, 'Popen') as launch:
            self.assertEqual(jobs.status(self.local)['status'], 'idle')
        launch.assert_not_called()
        self.assertFalse(self.local.exists())

    def test_repeated_start_does_not_launch_second_job_or_expose_credentials(self):
        process = Mock(pid=os.getpid())
        process.poll.return_value = None
        with patch.object(jobs.subprocess, 'Popen', return_value=process) as launch, \
             patch.object(research_results, 'fingerprint', return_value='version'), \
             patch('app.config.DATABASE_URL', 'postgresql://test:SECRET@localhost/test'):
            first = jobs.start(self.local)
            with self.assertRaises(jobs.ResearchBusy):
                jobs.start(self.local)
        self.assertEqual(launch.call_count, 1)
        args, kwargs = launch.call_args
        self.assertNotIn('SECRET', str(args))
        self.assertNotIn('SECRET', json.dumps(first))
        self.assertEqual(kwargs['env']['DATABASE_URL'], 'postgresql://test:SECRET@localhost/test')
        self.assertEqual(jobs.status(self.local)['job_id'], first['job_id'])

    def test_invalid_dates_do_not_create_a_job_or_launch_a_process(self):
        cases = [('2025-02-30',None), ('2025-2-01',None), ('2025-01-02','2025-01-01'),
                 ('2999-01-01',None), ('2025-01-01','2999-01-01'), ('2025-01-01T00:00:00',None)]
        with patch.object(jobs.subprocess, 'Popen') as launch:
            for start, end in cases:
                with self.subTest(start=start,end=end), self.assertRaises(ValueError):
                    jobs.start(self.local,start_date=start,end_date=end)
        launch.assert_not_called()
        self.assertFalse(self.local.exists())
        self.assertEqual(jobs.normalize_dates('2024-02-01','2024-02-29'),
                         {'start_date':'2024-02-01','end_date':'2024-02-29'})

    def test_custom_dates_reach_backtest_and_are_saved_in_the_published_report(self):
        import backtest_decision_center as backtest
        parameters = {'start_date':'2025-01-01','end_date':'2025-06-30','lot_size':1000}
        state = self.seed()
        state['parameters'] = parameters
        jobs._write(self.local,state)
        def execute():
            argv = sys.argv
            self.assertEqual(argv[argv.index('--start')+1],parameters['start_date'])
            self.assertEqual(argv[argv.index('--end')+1],parameters['end_date'])
            self.assertEqual(argv[argv.index('--lot-size')+1],'1000')
            self.result(Path(argv[argv.index('--report-json')+1]))
        with patch.object(research_results,'fingerprint',return_value='version'), \
             patch.object(backtest,'main',side_effect=execute), patch.object(sys,'argv',[]):
            self.assertEqual(jobs.run_job('test',self.local,target=self.target),0)
        report = json.loads(self.target.read_text())
        self.assertEqual(report['research_request'],parameters)
        self.assertEqual(jobs.status(self.local)['parameters'],parameters)

    def test_launch_failure_is_saved_without_replacing_report(self):
        with patch.object(jobs.subprocess, 'Popen', side_effect=OSError('cannot launch')), \
             patch.object(research_results, 'fingerprint', return_value='version'):
            with self.assertRaises(RuntimeError):
                jobs.start(self.local)
        self.assertEqual(jobs.status(self.local)['status'], 'failed')
        self.assertEqual(self.target.read_text(), 'original report')

    def test_success_publishes_complete_report_and_progress_survives_new_reader(self):
        self.seed()
        def worker(path):
            jobs.report_progress('scan', 'scanned 2/4', 2, 4)
            state = jobs.status(self.local)
            self.assertEqual((state['stage'],state['completed'],state['total']), ('scan',2,4))
            self.assertEqual(self.target.read_text(), 'original report')
            self.result(path)
        with patch.object(research_results, 'fingerprint', return_value='version'):
            self.assertEqual(jobs.run_job('test', self.local, worker, self.target), 0)
        self.assertEqual(jobs.status(self.local)['status'], 'completed')
        self.assertEqual(json.loads(self.target.read_text())['fingerprint'], 'version')
        self.assertFalse((self.local/'test.json').exists())

    def test_failure_preserves_old_report_and_redacts_error(self):
        self.seed()
        def worker(path):
            path.write_text('incomplete')
            raise RuntimeError('failed postgresql://test:SECRET@localhost/test')
        with patch.object(research_results, 'fingerprint', return_value='version'), redirect_stderr(io.StringIO()):
            self.assertEqual(jobs.run_job('test', self.local, worker, self.target), 1)
        self.assertEqual(self.target.read_text(), 'original report')
        state = jobs.status(self.local)
        self.assertEqual(state['status'], 'failed')
        self.assertNotIn('SECRET', state['message'])
        self.assertFalse((self.local/'test.json').exists())

    def test_version_change_during_run_cannot_publish_old_work_as_current(self):
        self.seed()
        current = ['version']
        def worker(path):
            self.result(path)
            current[0] = 'new-version'
        with patch.object(research_results, 'fingerprint', side_effect=lambda:current[0]), redirect_stderr(io.StringIO()):
            self.assertEqual(jobs.run_job('test', self.local, worker, self.target), 1)
        self.assertEqual(self.target.read_text(), 'original report')
        self.assertEqual(jobs.status(self.local)['status'], 'failed')

    def test_dead_worker_is_reported_as_interrupted_without_get_writing_state(self):
        self.seed(pid=99999999)
        before = (self.local/'state.json').read_bytes()
        self.assertEqual(jobs.status(self.local)['status'], 'interrupted')
        self.assertEqual((self.local/'state.json').read_bytes(), before)

    def test_cli_and_web_share_a_cross_process_lock(self):
        code = ('import sys\nfrom pathlib import Path\nfrom app.services.decision.research_jobs import file_lock,ResearchBusy\n'
                'try:\n with file_lock(Path(sys.argv[1])): pass\nexcept ResearchBusy: sys.exit(3)\n')
        with jobs.research_lock(self.local):
            self.assertTrue(jobs.status(self.local)['external_running'])
            with self.assertRaises(jobs.ResearchBusy):
                jobs.start(self.local)
            other = subprocess.run([sys.executable, '-c', code, str(self.local/'research.lock')],
                                   cwd=jobs.ROOT, capture_output=True, timeout=10)
            self.assertEqual(other.returncode, 3, other.stderr.decode(errors='replace'))
        other = subprocess.run([sys.executable, '-c', code, str(self.local/'research.lock')],
                               cwd=jobs.ROOT, capture_output=True, timeout=10)
        self.assertEqual(other.returncode, 0, other.stderr.decode(errors='replace'))

    def test_real_background_process_finishes_without_http_connection_or_database(self):
        # 同一個啟動流程與持久狀態，只以小型 worker 取代昂貴的全市場掃描。
        worker_script = Path(self.folder.name)/'worker.py'
        worker_script.write_text(
            'import json,sys,time\nfrom pathlib import Path\n'
            'from app.services.decision import research_jobs as jobs,research_results\n'
            'def work(path):\n'
            ' jobs.report_progress("scan","small worker",1,1)\n'
            ' time.sleep(.2)\n'
            ' path.write_text(json.dumps({"status":"in_sample","fingerprint":research_results.fingerprint(),'
            '"variants":[{"name":"test"}]}))\n'
            'raise SystemExit(jobs.run_job(sys.argv[1],Path(sys.argv[2]),work,Path(sys.argv[3])))\n', encoding='utf-8')
        real_popen = subprocess.Popen
        def launch(command, **kwargs):
            kwargs['env']['PYTHONPATH'] = str(jobs.ROOT)
            return real_popen([sys.executable,str(worker_script),command[-1],str(self.local),str(self.target)], **kwargs)
        with patch.object(jobs.subprocess, 'Popen', side_effect=launch):
            started = jobs.start(self.local,start_date='2025-01-01',end_date='2025-06-30')
        self.assertEqual(started['status'], 'running')
        process = jobs._processes[started['job_id']]
        self.assertEqual(process.wait(timeout=15), 0, (self.local/f"{started['job_id']}.log").read_text(encoding='utf-8'))
        self.assertEqual(jobs.status(self.local)['status'], 'completed')
        self.assertTrue(json.loads(self.target.read_text())['variants'])
        self.assertEqual(json.loads(self.target.read_text())['research_request'],
                         {'start_date':'2025-01-01','end_date':'2025-06-30'})


class ResearchJobApiTest(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(decision.router)
        self.client = TestClient(app)

    def test_get_never_launches_and_post_returns_accepted(self):
        with patch.object(jobs, 'status', return_value={'status':'idle'}), \
             patch.object(jobs, 'start', return_value={'status':'running','job_id':'test'}) as start:
            self.assertEqual(self.client.get('/api/screen/daily-decision/research/status').status_code, 200)
            start.assert_not_called()
            response = self.client.post('/api/screen/daily-decision/research/run')
            self.assertEqual(response.status_code, 202)
            self.assertEqual(response.json()['job_id'], 'test')
            start.assert_called_once_with(start_date='2024-07-01',end_date=None)

    def test_custom_dates_are_accepted_and_invalid_requests_never_start_work(self):
        with patch.object(jobs,'start',return_value={'status':'running','job_id':'test'}) as start:
            response = self.client.post('/api/screen/daily-decision/research/run',
                                        json={'start_date':'2025-01-01','end_date':'2025-06-30'})
            self.assertEqual(response.status_code,202)
            start.assert_called_once_with(start_date='2025-01-01',end_date='2025-06-30')
        invalid = [{'start_date':'2025-02-30'}, {'start_date':'2025-02-01','end_date':'2025-01-01'},
                   {'start_date':'2999-01-01'}, {'start_date':123}, {'start_date':None},
                   {'start_date':'2025-01-01','end_date':'2025-06-30T00:00:00'}, {'unexpected':True}]
        with patch.object(jobs,'start') as start:
            for payload in invalid:
                with self.subTest(payload=payload):
                    self.assertEqual(self.client.post('/api/screen/daily-decision/research/run',json=payload).status_code,422)
        start.assert_not_called()

    def test_duplicate_rejected_and_launch_error_is_redacted(self):
        with patch.object(jobs, 'start', side_effect=jobs.ResearchBusy('already running')):
            self.assertEqual(self.client.post('/api/screen/daily-decision/research/run').status_code, 409)
        with patch.object(jobs, 'start', side_effect=OSError('postgresql://user:SECRET@host/db')):
            response = self.client.post('/api/screen/daily-decision/research/run')
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('SECRET', response.text)
