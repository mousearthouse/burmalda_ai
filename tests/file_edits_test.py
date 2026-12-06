import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from core.state import SharedState
from main import build_agent


class FileEditsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.workspace = Path(directory.name)
        for setting in ("tools.filesystem.WORKSPACE", "core.instructions.WORKSPACE"):
            workspace_patch = patch(setting, self.workspace)
            workspace_patch.start()
            self.addCleanup(workspace_patch.stop)
        self.state = SharedState(self.workspace / "state.db")
        self.target = self.workspace / "notes.txt"
        self.original = "Первая\r\nСтарая\r\nТретья\r\n".encode("utf-8")
        self.target.write_bytes(self.original)

    def build(self, client, **kwargs):
        with patch("main.LLMClient", return_value=client):
            agent, stack = build_agent(state_store=self.state, **kwargs)
        self.addCleanup(stack.close)
        return agent

    def test_preview_and_user_approval_across_interfaces(self):
        model = Mock()
        model.get_last_request_stats.return_value = {}
        model.chat.return_value = {
            "role": "assistant",
            "tool_calls": [{"function": {
                "name": "propose_file_edit",
                "arguments": {
                    "path": "notes.txt",
                    "old_text": "Старая",
                    "new_text": "Новая\nДополнение",
                },
            }}],
        }
        cli = self.build(model)
        reply = cli.run("Исправь вторую строку в notes.txt")
        self.assertIn("-Старая", reply)
        self.assertIn("+Новая", reply)
        self.assertIn("/approve_edit 1", reply)
        self.assertEqual(self.target.read_bytes(), self.original)
        self.assertEqual(model.chat.call_count, 1)
        self.assertNotIn("apply_file_edit", cli.registry.tools)

        peer_model = Mock()
        other_owner = self.build(peer_model, owner_id="someone-else")
        self.assertIn("не найдена", other_owner.run("/approve_edit 1"))
        disabled_chat = self.build(peer_model, interface_source="telegram", allow_file_edits=False)
        self.assertIn("интерфейса владельца", disabled_chat.run("/approve_edit 1"))
        self.assertEqual(self.target.read_bytes(), self.original)

        web = self.build(peer_model, interface_source="web")
        self.assertIn("применена", web.run("/approve_edit 1"))
        expected = "Первая\r\nНовая\r\nДополнение\r\nТретья\r\n".encode("utf-8")
        self.assertEqual(self.target.read_bytes(), expected)
        self.assertIn("уже обработана", cli.run("/approve_edit 1"))
        peer_model.chat.assert_not_called()

    def test_rejects_edits_and_preserves_a_file_changed_after_preview(self):
        cli = self.build(Mock())
        first = self.state.propose_file_edit("local", "personal", "notes.txt", "Старая", "Новая")
        self.assertIn("отклонена", cli.run(f"/reject_edit {first['edit_id']}"))
        self.assertEqual(self.target.read_bytes(), self.original)

        second = self.state.propose_file_edit("local", "personal", "notes.txt", "Старая", "Новая")
        self.target.write_text("Изменено вручную", encoding="utf-8")
        self.assertIn("Файл изменился", cli.run(f"/approve_edit {second['edit_id']}"))
        self.assertEqual(self.target.read_text(encoding="utf-8"), "Изменено вручную")

    def test_creates_file_and_parent_only_after_approval(self):
        model = Mock()
        model.get_last_request_stats.return_value = {}
        model.chat.return_value = {
            "role": "assistant",
            "tool_calls": [{"function": {
                "name": "write_file",
                "arguments": {"path": "drafts/todo.txt", "content": "Мой план\n"},
            }}],
        }
        web = self.build(model, interface_source="web")
        turn = web.run_turn("Создай drafts/todo.txt")
        preview, = turn.approvals
        self.assertEqual(preview.path, "drafts/todo.txt")
        self.assertEqual(preview.operation, "create")
        self.assertIn("+Мой план", preview.diff)
        self.assertIn(f"/approve_edit {preview.edit_id}", turn.text)
        self.assertFalse((self.workspace / "drafts").exists())

        model_without_tools = Mock()
        disabled = self.build(model_without_tools, owner_id="guest", allow_file_edits=False)
        self.assertNotIn("write_file", disabled.registry.tools)
        self.assertNotIn("propose_file_edit", disabled.registry.tools)
        self.assertIn("интерфейса владельца", disabled.run(f"/approve_edit {preview.edit_id}"))

        cli = self.build(model_without_tools)
        self.assertIn("создан", cli.run(f"/approve_edit {preview.edit_id}"))
        target = self.workspace / preview.path
        self.assertEqual(target.read_bytes(), "Мой план\n".encode("utf-8"))
        model_without_tools.chat.assert_not_called()

    def test_rejects_creation_and_does_not_overwrite_new_file(self):
        agent = self.build(Mock())
        first = self.state.propose_file_creation("local", "personal", "declined.txt", "")
        self.assertIn("отклонена", agent.run(f"/reject_edit {first['edit_id']}"))
        self.assertFalse((self.workspace / "declined.txt").exists())

        second = self.state.propose_file_creation("local", "personal", "new.txt", "Черновик")
        target = self.workspace / "new.txt"
        target.write_text("Записано вручную", encoding="utf-8")
        self.assertIn("Файл изменился", agent.run(f"/approve_edit {second['edit_id']}"))
        self.assertEqual(target.read_text(encoding="utf-8"), "Записано вручную")


if __name__ == "__main__":
    unittest.main()
