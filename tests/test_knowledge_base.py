import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import config_data as config
from knowledge_base import KnowledgeBaseService


class KnowledgeBaseTest(unittest.TestCase):
    def setUp(self):
        work = config.BASE_DIR / "work"
        work.mkdir(exist_ok=True)
        self.temp = TemporaryDirectory(dir=work)
        self.md5 = Path(self.temp.name) / "md5.text"

    def tearDown(self):
        self.temp.cleanup()

    def service(self):
        service = KnowledgeBaseService.__new__(KnowledgeBaseService)
        service.chroma = Mock()
        service.spliter = Mock()
        service.spliter.split_text.return_value = ["第一段", "第二段"]
        return service

    def test_metadata_ids_and_content_deduplication(self):
        service = self.service()
        with patch.object(config, "md5_path", str(self.md5)):
            self.assertIn("Success", service.upload_by_str("示例文档", "example.txt"))
            kwargs = service.chroma.add_texts.call_args.kwargs
            self.assertEqual(len(kwargs["ids"]), 2)
            self.assertEqual(kwargs["metadatas"][0]["source"], "example.txt")
            self.assertEqual(kwargs["metadatas"][0]["chunk_id"], kwargs["ids"][0])
            self.assertIn("Repeat", service.upload_by_str("示例文档", "other.txt"))
            self.assertEqual(service.chroma.add_texts.call_count, 1)

    def test_failed_import_does_not_mark_document_complete(self):
        service = self.service()
        service.chroma.add_texts.side_effect = RuntimeError("embedding unavailable")
        with patch.object(config, "md5_path", str(self.md5)):
            with self.assertRaises(RuntimeError):
                service.upload_by_str("示例文档", "example.txt")
            self.assertFalse(self.md5.exists())
            first_ids = service.chroma.add_texts.call_args.kwargs["ids"]
            service.chroma.add_texts.side_effect = None
            service.upload_by_str("示例文档", "example.txt")
            self.assertEqual(first_ids, service.chroma.add_texts.call_args.kwargs["ids"])


if __name__ == "__main__":
    unittest.main()
