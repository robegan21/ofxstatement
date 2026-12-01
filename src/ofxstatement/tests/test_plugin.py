import unittest
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock


from importlib.metadata import EntryPoint, EntryPoints

from ofxstatement import plugin


class PluginTest(unittest.TestCase):
    def test_plugins_can_live_in_a_separate_namespace_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            portion = Path(directory) / "ofxstatement" / "plugins"
            portion.mkdir(parents=True)
            (portion / "namespace_probe.py").write_text("VALUE = 'separate plugin'\n")
            source = str(Path(__file__).resolve().parents[2])
            code = (
                "import sys; sys.path[:0] = sys.argv[1:]; "
                "from ofxstatement.plugins.namespace_probe import VALUE; "
                "sys.exit(0 if VALUE == 'separate plugin' else 1)"
            )
            subprocess.run(
                [sys.executable, "-S", "-c", code, source, directory],
                check=True,
                capture_output=True,
            )

    def test_get_plugin(self) -> None:
        class SamplePlugin(plugin.Plugin):
            def get_parser(self):
                return mock.Mock()

        ep = mock.Mock()
        ep.load.return_value = SamplePlugin
        ep_patch = mock.patch(
            "ofxstatement.plugin.entry_points", return_value=EntryPoints([ep])
        )
        with ep_patch:
            p = plugin.get_plugin("sample", mock.Mock("UI"), mock.Mock("Settings"))
            self.assertIsInstance(p, SamplePlugin)

    def test_get_plugin_conflict(self) -> None:
        ep = mock.Mock()

        ep_patch = mock.patch(
            "ofxstatement.plugin.entry_points", return_value=EntryPoints([ep, ep])
        )
        with ep_patch:
            with self.assertRaises(plugin.PluginNameConflict):
                plugin.get_plugin("conflicting", mock.Mock("UI"), mock.Mock("Settings"))

    def test_get_plugin_not_found(self) -> None:
        with self.assertRaises(plugin.PluginNotRegistered):
            plugin.get_plugin("not_existing", mock.Mock("UI"), mock.Mock("Settings"))

    def test_get_plugin_ignores_other_entry_point_groups(self) -> None:
        eps = EntryPoints(
            [
                EntryPoint(
                    name="sample",
                    value="ofxstatement.plugin:Plugin",
                    group="ofxstatement",
                ),
                EntryPoint(
                    name="sample", value="unittest.mock:Mock", group="console_scripts"
                ),
            ]
        )
        with mock.patch("ofxstatement.plugin.entry_points", side_effect=eps.select):
            p = plugin.get_plugin("sample", mock.Mock("UI"), {})
        self.assertIsInstance(p, plugin.Plugin)

    def test_get_plugin_rejects_unrelated_entry_point(self) -> None:
        eps = EntryPoints(
            [EntryPoint(name="sample", value="unittest.mock:Mock", group="other")]
        )
        with mock.patch("ofxstatement.plugin.entry_points", side_effect=eps.select):
            with self.assertRaises(plugin.PluginNotRegistered):
                plugin.get_plugin("sample", mock.Mock("UI"), {})
