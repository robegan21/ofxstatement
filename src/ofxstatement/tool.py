"""Command line tool for converting statements to OFX format"""

import os
import argparse
import shlex
import subprocess
import logging
import platform
import sys
import contextlib
import tempfile

from importlib.metadata import version


from ofxstatement import ui, configuration, plugin, ofx, exceptions
from ofxstatement.statement import validate_statement
from typing import Optional, TextIO, Generator

log = logging.getLogger(__name__)


@contextlib.contextmanager
def smart_open(
    filename: Optional[str] = None, encoding: Optional[str] = None
) -> Generator[TextIO, None, None]:
    """Write private files atomically, or use stdout without closing it.

    Keep an existing destination intact if writing fails. Temporary files live
    beside the destination so replacement stays on the same filesystem.
    """
    if not filename or filename == "-":
        yield sys.stdout
        return

    if os.path.islink(filename):
        raise OSError("Refusing to write to a symbolic link")
    directory = os.path.dirname(os.path.abspath(filename))
    fd, temporary = tempfile.mkstemp(prefix=".ofxstatement-", dir=directory)
    try:
        try:
            fh = os.fdopen(fd, "w", encoding=encoding)
        except BaseException:
            os.close(fd)
            raise
        with fh:
            yield fh
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(temporary, filename)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def get_version() -> str:
    return version("ofxstatement")


def configure_logging(args: argparse.Namespace) -> None:
    format = "%(levelname)s: %(message)s"
    arg_level = logging.DEBUG if args.debug else logging.INFO
    logging.basicConfig(format=format, level=arg_level)


def make_args_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Tool to convert proprietary bank statement " + "to OFX format."
    )
    parser.add_argument(
        "--version",
        action="version",
        version="%%(prog)s %s" % get_version(),
        help="show current version",
    )
    parser.add_argument(
        "-d",
        "--debug",
        action="store_true",
        default=False,
        help="show debugging information",
    )

    subparsers = parser.add_subparsers(title="action")

    # convert
    parser_convert = subparsers.add_parser("convert", help="convert to OFX")

    parser_convert.add_argument(
        "-c",
        "--config",
        metavar="myconfig.ini",
        default=None,
        help="custom config file to use",
    )
    parser_convert.add_argument(
        "-t",
        "--type",
        required=True,
        help=(
            "input file type. This is a section in "
            "the config file or plugin name if you "
            "have no config file."
        ),
    )
    parser_convert.add_argument(
        "-p",
        "--pretty",
        action="store_true",
        default=False,
        help="produce pretty xml with nested tags properly indented.",
    )
    parser_convert.add_argument("input", help="input file to process")
    parser_convert.add_argument(
        "--strict",
        action="store_true",
        help="require complete transactions, unique FITIDs and exact bank balances",
    )
    parser_convert.add_argument(
        "output",
        help=(
            "output (OFX) file to produce where a minus (-) "
            "means writing to standard output instead"
        ),
    )
    parser_convert.set_defaults(func=convert)

    # list-plugins
    parser_list = subparsers.add_parser("list-plugins", help="list available plugins")
    parser_list.set_defaults(func=list_plugins)

    # edit-config
    parser_edit = subparsers.add_parser(
        "edit-config", help=("open configuration file in " "default editor")
    )
    parser_edit.set_defaults(func=edit_config)

    return parser


def list_plugins(args: argparse.Namespace) -> None:
    available_plugins = plugin.list_plugins()
    if not available_plugins:
        print("No plugins available. Install plugin eggs or create your own.")
        print("See https://github.com/kedder/ofxstatement for more info.")

    else:
        print("The following plugins are available: ")
        print("")
        for name, plclass in available_plugins:
            if plclass.__doc__:
                title = plclass.__doc__.splitlines()[0]
            else:
                title = ""
            print("  %-16s %s" % (name, title))


def edit_config(args: argparse.Namespace) -> None:
    editors = {"Linux": "vim", "Darwin": "vi", "Windows": "notepad"}
    editor = os.environ.get("EDITOR", editors[platform.system()])
    configfname = configuration.get_default_location()
    configdir = os.path.dirname(configfname)
    if not os.path.exists(configdir):
        log.info("Creating confugration directory: %s" % configdir)
        os.makedirs(configdir, mode=0o700)
    log.info("Running editor: %s %s" % (editor, configfname))
    subprocess.call(shlex.split(editor, posix=(os.name == "posix")) + [configfname])


def convert(args: argparse.Namespace) -> int:
    if args.output != "-":
        try:
            same_path = os.path.abspath(args.input) == os.path.abspath(args.output)
            same_file = (
                os.path.exists(args.input)
                and os.path.exists(args.output)
                and os.path.samefile(args.input, args.output)
            )
            if same_path or same_file:
                log.error("Input and output must be different files")
                return 1
        except OSError as e:
            log.error("Cannot check output path: %s", e)
            return 1

    appui = ui.UI()
    config = configuration.read(args.config)

    if config is None:
        # No configuration mode
        settings = {}
        pname = args.type
    else:
        # Configuration is loaded
        if args.type not in config:
            log.error("No section '%s' in config file." % args.type)
            log.error(
                "Edit configuration using ofxstatement edit-config and "
                "add section [%s]." % args.type
            )
            return 1  # error

        settings = dict(config[args.type])

        pname = settings.get("plugin", None)
        if not pname:
            log.error("Specify 'plugin' setting for section [%s]" % args.type)
            return 1  # error

    # pick and configure plugin
    try:
        p = plugin.get_plugin(pname, appui, settings)
    except plugin.PluginNotRegistered:
        log.error("No plugin named '%s' is found" % pname)
        return 1  # error

    # process the input and produce output
    try:
        parser = p.get_parser(args.input)
        statement = parser.parse()
    except exceptions.ParseError as e:
        log.error("Parse error on line %s: %s" % (e.lineno, e.message))
        return 2  # parse error
    except (AssertionError, ValueError, ArithmeticError, OSError) as e:
        message = e.message if isinstance(e, exceptions.ValidationError) else str(e)
        log.error("Statement parsing failed: %s", message)
        return 2

    # Validate the statement
    try:
        statement.assert_valid()
        if getattr(args, "strict", False) is True:
            validate_statement(statement)
    except AssertionError as e:
        message = e.message if isinstance(e, exceptions.ValidationError) else str(e)
        log.error("Statement validation error: %s", message)
        return 2  # Validation error

    encoding = settings.get("encoding", "utf-8")
    try:
        writer = ofx.OfxWriter(statement)
        xml = writer.toxml(pretty=args.pretty, encoding=encoding)
        # Check representability before opening a destination, including stdout.
        xml.encode(encoding)
        with smart_open(args.output, encoding) as out:
            out.write(xml)
    except (OSError, UnicodeError, LookupError, exceptions.ValidationError) as e:
        log.error(
            "Cannot write OFX output: %s",
            e.message if isinstance(e, exceptions.ValidationError) else e,
        )
        return 2

    n_lines = len(statement.lines)
    n_invest_lines = len(statement.invest_lines)
    log.info(
        "Conversion completed: (%d line%s, %d invest-line%s) %s"
        % (
            n_lines,
            "s" if n_lines != 1 else "",
            n_invest_lines,
            "s" if n_invest_lines != 1 else "",
            args.input,
        )
    )
    return 0  # success


def run(argv=None) -> int:
    parser = make_args_parser()
    args = parser.parse_args(argv)
    configure_logging(args)

    if not hasattr(args, "func"):
        parser.print_usage()
        parser.exit(1)

    return args.func(args)
