import unittest

from pydantic import ValidationError

from app.runs.schemas import CreateRunRequest


class RepositoryRunContextTests(unittest.TestCase):
    def test_repository_context_can_exceed_twenty_files(self):
        files = [{"path": f"src/file{i}.py", "content": "pass", "hash": "hash"} for i in range(100)]
        request = CreateRunRequest(specification_version=1, files=files)
        self.assertEqual(len(request.files), 100)

    def test_context_remains_bounded_and_required(self):
        for files in ([], [{}] * 5001):
            with self.assertRaises(ValidationError):
                CreateRunRequest(specification_version=1, files=files)
