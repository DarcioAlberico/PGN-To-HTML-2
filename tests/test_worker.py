# -*- coding: utf-8 -*-
"""BackgroundWorker (F5.1): tarefas em serie fora da thread da UI, sem Qt."""
import threading
import unittest

from worker import BackgroundWorker


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.worker = BackgroundWorker()

    def tearDown(self):
        self.worker.shutdown()

    def test_result_comes_back_as_done_event(self):
        job = self.worker.submit(lambda progress, cancel: 6 * 7)
        self.assertTrue(self.worker.wait(5))
        self.assertEqual(self.worker.drain(), [("done", job, 42)])

    def test_jobs_run_one_at_a_time_in_order(self):
        running = []
        overlap = []
        release = threading.Event()

        def task(name):
            def fn(progress, cancel):
                if running:
                    overlap.append(name)
                running.append(name)
                release.wait(2)
                running.remove(name)
                return name
            return fn

        first, second = self.worker.submit(task("a")), self.worker.submit(task("b"))
        self.assertTrue(self.worker.busy)
        release.set()
        self.assertTrue(self.worker.wait(5))
        self.assertEqual(overlap, [])
        self.assertEqual(self.worker.drain(), [("done", first, "a"), ("done", second, "b")])
        self.assertFalse(self.worker.busy)

    def test_progress_events_precede_the_result(self):
        def fn(progress, cancel):
            progress("1/2")
            progress("2/2")
            return "ok"

        job = self.worker.submit(fn)
        self.worker.wait(5)
        self.assertEqual(self.worker.drain(), [("status", job, "1/2"), ("status", job, "2/2"), ("done", job, "ok")])

    def test_failure_becomes_error_event_and_worker_keeps_going(self):
        def broken(progress, cancel):
            raise ValueError("arquivo corrompido")

        failed = self.worker.submit(broken)
        after = self.worker.submit(lambda progress, cancel: "seguiu")
        self.worker.wait(5)
        self.assertEqual(self.worker.drain(), [("error", failed, "arquivo corrompido"), ("done", after, "seguiu")])

    def test_error_without_message_uses_the_exception_name(self):
        def broken(progress, cancel):
            raise KeyError()

        job = self.worker.submit(broken)
        self.worker.wait(5)
        self.assertEqual(self.worker.drain(), [("error", job, "KeyError")])

    def test_cancel_is_seen_by_the_running_job_and_reset_for_the_next(self):
        started = threading.Event()

        def long_task(progress, cancel):
            started.set()
            return cancel.wait(5)

        cancelled = self.worker.submit(long_task)
        started.wait(5)
        self.worker.cancel()
        fresh = self.worker.submit(lambda progress, cancel: cancel.is_set())
        self.worker.wait(5)
        self.assertEqual(self.worker.drain(), [("done", cancelled, True), ("done", fresh, False)])

    def test_shutdown_stops_the_thread(self):
        self.worker.submit(lambda progress, cancel: None)
        self.worker.wait(5)
        self.worker.shutdown()
        self.assertFalse(self.worker._thread.is_alive())

    def test_new_job_after_shutdown_starts_a_new_thread(self):
        self.worker.submit(lambda progress, cancel: None)
        self.worker.wait(5)
        self.worker.shutdown()
        job = self.worker.submit(lambda progress, cancel: "de novo")
        self.assertTrue(self.worker.wait(5))
        self.assertIn(("done", job, "de novo"), self.worker.drain())


class WorkerProcessExitTests(unittest.TestCase):
    def test_stuck_task_does_not_keep_the_program_alive(self):
        """A janela fechou: o processo termina mesmo com uma tarefa presa."""
        import os
        import subprocess
        import sys

        project = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PGN_To_HTML_2")
        script = (
            "import sys, threading; sys.path.insert(0, sys.argv[1]);"
            "from worker import BackgroundWorker; w = BackgroundWorker();"
            "w.submit(lambda progress, cancel: threading.Event().wait());"
            "w.wait(0.2); print('saiu')"
        )
        completed = subprocess.run([sys.executable, "-c", script, project], capture_output=True, text=True, timeout=20)
        self.assertEqual(completed.stdout.strip(), "saiu")
        self.assertEqual(completed.returncode, 0)


if __name__ == "__main__":
    unittest.main()
