import io
import os
import sys
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "engine")))

import llm_client  # noqa: E402
import main  # noqa: E402

LISTED = SimpleNamespace(models=[SimpleNamespace(model="qwen3.5:9b"),
                                 SimpleNamespace(model="qwen3.5-9b-heretic-v2:latest")])


class ModelCommandTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(llm_client.set_model, llm_client.MODEL)
        self.addCleanup(llm_client.set_intimate_model, llm_client.INTIMATE_MODEL)
        llm_client.set_model("qwen3.5:9b")
        llm_client.set_intimate_model(None)
        for name, value in (("list", mock.Mock(return_value=LISTED)), ("chat", mock.Mock())):
            patch = mock.patch.object(llm_client.ollama, name, value)
            setattr(self, name, patch.start())
            self.addCleanup(patch.stop)

    def run_command(self, argument):
        out = io.StringIO()
        with redirect_stdout(out):
            main.handle_model_command(argument)
        return out.getvalue()

    def test_no_argument_lists_models(self):
        text = self.run_command("")
        self.assertIn("model qwen3.5:9b", text)
        self.assertIn("qwen3.5-9b-heretic-v2", text)
        self.chat.assert_not_called()

    def test_switch_preloads_and_every_call_uses_it(self):
        self.run_command("qwen3.5-9b-heretic-v2")
        self.assertEqual(llm_client.MODEL, "qwen3.5-9b-heretic-v2")
        self.assertEqual(self.chat.call_args.kwargs["options"]["num_ctx"], llm_client.NUM_CTX)
        self.chat.return_value = SimpleNamespace(message=SimpleNamespace(content="{}"), done_reason="stop",
                                                 prompt_eval_count=10, eval_count=1)
        llm_client.generate_router_response("s", "p")
        self.assertEqual(self.chat.call_args.kwargs["model"], "qwen3.5-9b-heretic-v2")

    def test_latest_and_case_are_forgiven(self):
        self.run_command("Qwen3.5-9B-Heretic-v2:latest")
        self.assertEqual(llm_client.MODEL, "qwen3.5-9b-heretic-v2")

    def test_unknown_model_changes_nothing(self):
        text = self.run_command("llama9")
        self.assertIn("No installed model", text)
        self.assertEqual(llm_client.MODEL, "qwen3.5:9b")
        self.chat.assert_not_called()

    def test_failed_load_changes_nothing(self):
        self.chat.side_effect = RuntimeError("out of memory")
        text = self.run_command("qwen3.5-9b-heretic-v2")
        self.assertIn("Nothing changed", text)
        self.assertEqual(llm_client.MODEL, "qwen3.5:9b")

    def test_intimate_model_on_and_off(self):
        self.run_command("intimate qwen3.5-9b-heretic-v2")
        self.assertEqual(llm_client.INTIMATE_MODEL, "qwen3.5-9b-heretic-v2")
        self.assertEqual(llm_client.MODEL, "qwen3.5:9b")
        self.chat.assert_not_called()   # not preloaded: it would evict the main model
        self.run_command("intimate off")
        self.assertIsNone(llm_client.INTIMATE_MODEL)

    def test_ollama_down(self):
        self.list.side_effect = ConnectionError("refused")
        self.assertIn("Can't reach Ollama", self.run_command("qwen3.5:9b"))


if __name__ == "__main__":
    unittest.main()
