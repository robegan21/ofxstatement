import os
import platform
import unittest
import tempfile
import io
import logging
import logging.handlers
import shutil
import stat
from typing import Dict
from unittest import mock

from ofxstatement import tool, statement, configuration, parser, exceptions


class ToolTests(unittest.TestCase):
    def test_convert_strict_is_opt_in_and_preserves_existing_output(self) -> None:
        destination = os.path.join(self.tmpdir, "output.ofx")
        args = mock.Mock(
            type="test",
            input="input.csv",
            output=destination,
            pretty=False,
            strict=False,
        )
        sample_plugin = mock.Mock()
        sample_plugin.get_parser.return_value.parse.return_value = statement.Statement()
        with (
            mock.patch("ofxstatement.configuration.read", return_value=None),
            mock.patch("ofxstatement.plugin.get_plugin", return_value=sample_plugin),
        ):
            self.assertEqual(tool.convert(args), 0)
            with open(destination) as source:
                previous = source.read()
            args.strict = True
            self.assertEqual(tool.convert(args), 2)
        with open(destination) as source:
            self.assertEqual(source.read(), previous)

    def test_convert_handles_validation_failure_inside_parser(self) -> None:
        sample_plugin = mock.Mock()
        sample_plugin.get_parser.return_value.parse.side_effect = (
            exceptions.ValidationError(
                "synthetic failure", {"private": "must not appear in logs"}
            )
        )
        destination = os.path.join(self.tmpdir, "output.ofx")
        args = mock.Mock(type="test", input="input.csv", output=destination)
        with (
            mock.patch("ofxstatement.configuration.read", return_value=None),
            mock.patch("ofxstatement.plugin.get_plugin", return_value=sample_plugin),
        ):
            self.assertEqual(tool.convert(args), 2)
        self.assertFalse(os.path.exists(destination))
        self.assertNotIn("must not appear", self.log.getvalue())

    def test_smart_open_preserves_destination_on_failure(self) -> None:
        destination = os.path.join(self.tmpdir, "output.ofx")
        with open(destination, "w") as out:
            out.write("previous output")
        with self.assertRaises(RuntimeError):
            with tool.smart_open(destination) as out:
                out.write("incomplete output")
                raise RuntimeError("synthetic write failure")
        with open(destination) as source:
            self.assertEqual(source.read(), "previous output")
        self.assertEqual(os.listdir(self.tmpdir), ["output.ofx"])

    @unittest.skipIf(os.name == "nt", "POSIX file permissions")
    def test_smart_open_creates_private_output(self) -> None:
        destination = os.path.join(self.tmpdir, "output.ofx")
        old_umask = os.umask(0o022)
        try:
            with tool.smart_open(destination) as out:
                out.write("private output")
        finally:
            os.umask(old_umask)
        self.assertEqual(stat.S_IMODE(os.stat(destination).st_mode), 0o600)

    def test_smart_open_preserves_destination_if_replace_fails(self) -> None:
        destination = os.path.join(self.tmpdir, "output.ofx")
        with open(destination, "w") as out:
            out.write("previous output")
        with mock.patch("ofxstatement.tool.os.replace", side_effect=OSError("denied")):
            with self.assertRaises(OSError):
                with tool.smart_open(destination) as out:
                    out.write("new output")
        with open(destination) as source:
            self.assertEqual(source.read(), "previous output")
        self.assertEqual(os.listdir(self.tmpdir), ["output.ofx"])

    @unittest.skipIf(os.name == "nt", "symlink creation may require privileges")
    def test_smart_open_rejects_symlinks(self) -> None:
        target = os.path.join(self.tmpdir, "target")
        destination = os.path.join(self.tmpdir, "link")
        with open(target, "w") as out:
            out.write("untouched")
        os.symlink(target, destination)
        with self.assertRaises(OSError):
            with tool.smart_open(destination):
                self.fail("symlink was followed")
        with open(target) as source:
            self.assertEqual(source.read(), "untouched")

    def test_smart_open_keeps_stdout_open(self) -> None:
        stdout = io.StringIO()
        with mock.patch("sys.stdout", stdout):
            with tool.smart_open("-") as out:
                out.write("OFX")
        self.assertFalse(stdout.closed)
        self.assertEqual(stdout.getvalue(), "OFX")

    def test_convert_rejects_same_input_and_output(self) -> None:
        path = os.path.join(self.tmpdir, "statement.csv")
        with open(path, "w") as source:
            source.write("original CSV")
        args = mock.Mock(input=path, output=path)
        self.assertEqual(tool.convert(args), 1)
        with open(path) as source:
            self.assertEqual(source.read(), "original CSV")

    @unittest.skipIf(os.name == "nt", "hardlink support varies")
    def test_convert_rejects_input_hardlink(self) -> None:
        source = os.path.join(self.tmpdir, "statement.csv")
        destination = os.path.join(self.tmpdir, "output.ofx")
        with open(source, "w") as out:
            out.write("original CSV")
        os.link(source, destination)
        self.assertEqual(tool.convert(mock.Mock(input=source, output=destination)), 1)

    def test_convert_preserves_output_on_encoding_error(self) -> None:
        destination = os.path.join(self.tmpdir, "output.ofx")
        with open(destination, "w") as out:
            out.write("previous output")
        config = {"test": {"plugin": "sample", "encoding": "ascii"}}
        sample_plugin = mock.Mock()
        sample_plugin.get_parser.return_value.parse.return_value = statement.Statement()
        args = mock.Mock(
            type="test", input="synthetic.csv", output=destination, pretty=False
        )
        with (
            mock.patch("ofxstatement.configuration.read", return_value=config),
            mock.patch("ofxstatement.plugin.get_plugin", return_value=sample_plugin),
            mock.patch("ofxstatement.ofx.OfxWriter.toxml", return_value="café"),
        ):
            self.assertEqual(tool.convert(args), 2)
        with open(destination) as source:
            self.assertEqual(source.read(), "previous output")

    def test_convert_configured(self) -> None:
        inputfname = os.path.join(self.tmpdir, "input")
        outputfname = os.path.join(self.tmpdir, "output")
        args = mock.Mock(type="test", input=inputfname, output=outputfname)

        config = {"test": {"plugin": "sample"}}

        parser = mock.Mock()
        parser.parse.return_value = statement.Statement()

        sample_plugin = mock.Mock()
        sample_plugin.get_parser.return_value = parser

        configpatch = mock.patch("ofxstatement.configuration.read", return_value=config)

        pluginpatch = mock.patch(
            "ofxstatement.plugin.get_plugin", return_value=sample_plugin
        )

        with configpatch, pluginpatch:
            ret = tool.convert(args)

        self.assertEqual(ret, 0)
        self.assertEqual(
            self.log.getvalue().splitlines(),
            ["INFO: Conversion completed: (0 lines, 0 invest-lines) %s" % inputfname],
        )

    def test_convert_noconf(self) -> None:
        inputfname = os.path.join(self.tmpdir, "input")
        outputfname = os.path.join(self.tmpdir, "output")
        args = mock.Mock(type="test", input=inputfname, output=outputfname)

        parser = mock.Mock()
        parser.parse.return_value = statement.Statement()

        sample_plugin = mock.Mock()
        sample_plugin.get_parser.return_value = parser

        noconfigpatch = mock.patch("ofxstatement.configuration.read", return_value=None)
        pluginpatch = mock.patch(
            "ofxstatement.plugin.get_plugin", return_value=sample_plugin
        )

        with noconfigpatch, pluginpatch:
            ret = tool.convert(args)

        self.assertEqual(ret, 0)

        self.assertEqual(
            self.log.getvalue().splitlines(),
            ["INFO: Conversion completed: (0 lines, 0 invest-lines) %s" % inputfname],
        )

    def test_convert_parseerror(self) -> None:
        inputfname = os.path.join(self.tmpdir, "input")
        outputfname = os.path.join(self.tmpdir, "output")

        class FailingParser(parser.StatementParser):
            def parse(self):
                raise exceptions.ParseError(23, "Catastrophic error")

        sample_plugin = mock.Mock()
        sample_plugin.get_parser.return_value = FailingParser()

        noconfigpatch = mock.patch("ofxstatement.configuration.read", return_value=None)

        pluginpatch = mock.patch(
            "ofxstatement.plugin.get_plugin", return_value=sample_plugin
        )

        with noconfigpatch, pluginpatch:
            ret = tool.run(["convert", "-t test", inputfname, outputfname])

        self.assertEqual(ret, 2)
        self.assertEqual(
            self.log.getvalue().splitlines(),
            ["ERROR: Parse error on line 23: Catastrophic error"],
        )

    def test_list_plugins_plugins(self) -> None:
        pl1 = mock.Mock(__doc__="Plugin one")
        pl2 = mock.Mock()
        plugins = [("pl1", pl1), ("pl2", pl2)]

        pluginpatch = mock.patch(
            "ofxstatement.plugin.list_plugins", return_value=plugins
        )
        outpatch = mock.patch("sys.stdout", self.log)

        with pluginpatch, outpatch:
            tool.run(["list-plugins"])

        self.assertEqual(
            self.log.getvalue().splitlines(),
            [
                "The following plugins are available: ",
                "",
                "  pl1              Plugin one",
                "  pl2              ",
            ],
        )

    def test_list_plugins_noplugins(self) -> None:
        pluginpatch = mock.patch("ofxstatement.plugin.list_plugins", return_value=[])
        outpatch = mock.patch("sys.stdout", self.log)
        with pluginpatch, outpatch:
            tool.run(["list-plugins"])

        self.assertEqual(
            self.log.getvalue().splitlines(),
            [
                "No plugins available. Install plugin eggs or create your own.",
                "See https://github.com/kedder/ofxstatement for more info.",
            ],
        )

    def test_editconfig_noconfdir(self) -> None:
        # config directory does not exist yet
        confdir = os.path.join(self.tmpdir, "config")
        confpath = os.path.join(confdir, "config.ini")
        locpatch = mock.patch.object(
            configuration, "get_default_location", return_value=confpath
        )

        call = mock.Mock()
        makedirs = mock.Mock()
        mkdirspatch = mock.patch("os.makedirs", makedirs)
        subprocesspatch = mock.patch("subprocess.call", call)
        envpatch = mock.patch("os.environ", {"EDITOR": "notepad.exe"})

        with locpatch, envpatch, mkdirspatch, subprocesspatch:
            tool.run(["edit-config"])

        makedirs.assert_called_once_with(confdir, mode=0o700)
        call.assert_called_once_with(["notepad.exe", confpath])

    def test_editconfig_existing(self) -> None:
        # config directory already exists
        confpath = os.path.join(self.tmpdir, "config.ini")
        locpatch = mock.patch.object(
            configuration, "get_default_location", return_value=confpath
        )
        makedirs = mock.Mock()
        mkdirspatch = mock.patch("os.makedirs", makedirs)

        call = mock.Mock()
        subprocesspatch = mock.patch("subprocess.call", call)

        env: Dict[str, str] = {}
        envpatch = mock.patch("os.environ", env)

        with locpatch, envpatch, mkdirspatch, subprocesspatch:
            tool.run(["edit-config"])

        self.assertEqual(makedirs.mock_calls, [])
        editors = {"Linux": "vim", "Darwin": "vi", "Windows": "notepad"}
        call.assert_called_once_with([editors[platform.system()], confpath])

    def setUp(self) -> None:
        self.tmpdir = tempfile.mkdtemp(suffix="ofxstatement")
        self.setUpLogging()

    def tearDown(self) -> None:
        self.tearDownLogging()
        shutil.rmtree(self.tmpdir)

    def setUpLogging(self) -> None:
        self.log = io.StringIO()
        fmt = logging.Formatter("%(levelname)s: %(message)s")
        self.loghandler = logging.StreamHandler(self.log)
        self.loghandler.setFormatter(fmt)
        logging.root.addHandler(self.loghandler)
        logging.root.setLevel(logging.INFO)

    def tearDownLogging(self) -> None:
        logging.root.removeHandler(self.loghandler)
