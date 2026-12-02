import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import config_data as config


class StreamlitTest(unittest.TestCase):
    def test_chat_page_completes_demo_and_displays_sources(self):
        work = config.BASE_DIR / "work"
        work.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=work) as tmp, patch.object(config, "history_directory", tmp), patch.object(config, "agent_mode", "demo"):
            app = AppTest.from_file(str(config.BASE_DIR / "app_chat.py"), default_timeout=20).run()
            self.assertFalse(app.exception)
            app.chat_input[0].set_value("帮我查订单 A1001，不能退怎么洗？").run()
            self.assertFalse(app.exception)
            text = "\n".join(item.value for item in app.markdown)
            self.assertIn("平铺", text)
            self.assertIn("来源", text)
            self.assertEqual("查询完成", app.status[0].label)
            self.assertEqual(len(app.json), 0)
            self.assertEqual(len(app.code), 0)
            app.toggle[0].set_value(True).run()
            self.assertFalse(app.exception)
            self.assertGreater(len(app.json), 0)
            app.chat_input[0].set_value("那这件怎么洗？").run()
            self.assertFalse(app.exception)
            self.assertIn("羊毛", "\n".join(item.value for item in app.markdown))
            self.assertIn("3 次工具调用", app.status[0].label)
            app.toggle[0].set_value(False).run()
            self.assertEqual(len(app.json), 0)

    def test_upload_page_renders_without_calling_cloud(self):
        app = AppTest.from_file(str(config.BASE_DIR / "app_upload.py")).run()
        self.assertFalse(app.exception)
        self.assertIn("TXT", app.caption[0].value)


if __name__ == "__main__":
    unittest.main()
