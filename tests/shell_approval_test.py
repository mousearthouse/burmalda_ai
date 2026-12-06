import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from core.state import SharedState
from main import build_agent


class ShellApprovalTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.workspace = Path(directory.name).resolve()
        shell_root = patch("tools.shell.SHELL_ROOT", self.workspace)
        shell_root.start()
        self.addCleanup(shell_root.stop)
        self.state = SharedState(self.workspace / "state.db")

    def build(self, model, **kwargs):
        with patch("main.LLMClient", return_value=model):
            agent, stack = build_agent(state_store=self.state, **kwargs)
        self.addCleanup(stack.close)
        return agent

    def test_shell_command_waits_for_owner_and_runs_once(self):
        command = "echo approval-test"
        model = Mock()
        model.context_window_tokens = 12000
        model.estimate_request_tokens.return_value = 100
        model.get_last_request_stats.return_value = {}
        model.chat.return_value = {
            "role": "assistant",
            "tool_calls": [{"function": {
                "name": "run_command",
                "arguments": {"command": command, "cwd": ".", "timeout_seconds": 5},
            }}],
        }

        with patch("core.state.run_command", return_value={"exit_code": 0, "output": "approval-test"}) as runner:
            web = self.build(model, interface_source="web")
            turn = web.run_turn("Запусти shell-команду")
            preview, = turn.approvals
            self.assertEqual(preview.command, command)
            self.assertEqual(preview.cwd, str(self.workspace))
            self.assertEqual(preview.timeout_seconds, 5)
            self.assertIn(f"/approve_command {preview.command_id}", turn.text)
            runner.assert_not_called()

            decision = f"/approve_command {preview.command_id}"
            unused_model = Mock()
            another_owner = self.build(unused_model, owner_id="someone-else")
            self.assertIn("не найдена", another_owner.run(decision))
            another_dialog = self.build(unused_model, conversation_id="another")
            self.assertIn("не найдена", another_dialog.run(decision))
            guest = self.build(unused_model, interface_source="telegram", allow_file_edits=False)
            self.assertNotIn("run_command", guest.registry.tools)
            self.assertIn("интерфейса владельца", guest.run(decision))
            runner.assert_not_called()

            cli = self.build(unused_model)
            self.assertIn("approval-test", cli.run(decision))
            self.assertIn("уже обработана", web.run(decision))
            runner.assert_called_once_with(command, cwd=str(self.workspace), timeout_seconds=5)
            unused_model.chat.assert_not_called()

    def test_rejected_shell_command_cannot_be_approved_later(self):
        proposal = self.state.propose_shell_command("local", "personal", "echo approval-test")
        command_id = proposal["command_id"]
        cli = self.build(Mock())
        with patch("core.state.run_command") as runner:
            self.assertIn("отклонена", cli.run(f"/reject_command {command_id}"))
            self.assertIn("уже обработана", cli.run(f"/approve_command {command_id}"))
            runner.assert_not_called()


if __name__ == "__main__":
    unittest.main()
