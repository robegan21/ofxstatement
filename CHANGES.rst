Changes
-------

0.9.4 (unreleased)
==================

- Restrict plugin lookup to the ``ofxstatement`` entry-point group, avoiding
  collisions with unrelated installed applications.
- Write OFX output atomically with private permissions, preserve existing files
  on errors, and reject output symlinks and input/output file aliases.
- Add an opt-in ``parse_amount`` helper with explicit number separators and
  grouping validation (#67). Existing decimal parsing remains compatible.
- Fix ``BUYDEBT`` validation fallthrough using alp3's change from PR #377.
- Keep field validation active under ``python -O`` while retaining compatibility
  with plugins catching ``AssertionError``. Reject non-finite OFX amounts and
  XML-invalid text, and report parser validation failures without dumping objects.
- Add opt-in ``convert --strict`` validation for complete metadata, unique FITIDs
  and exact bank reconciliation without tightening legacy plugin requirements.
- Add opt-in transaction ID ``version=2`` with structured fields and payee /
  reference information. Preserve existing FITIDs and suffixes by default (#88).
- Reuse PR #263's separate investment parser hook and wire it into the generic
  parse loop as requested in the maintainer's review.
- Adapt PR #377's security serialization using explicit plugin-supplied ID and
  asset types, including required debt metadata, without guessing CUSIPs.
- Allow plugins to supply a separate ``balance_date`` for ``DTASOF`` while
  preserving existing period dates and legacy fallback behavior (#102, #103).
- Restore namespace registration for editable core installations alongside
  legacy namespace plugins (#330), using standard-library namespace extension.
- Reject non-finite reconciliation inputs before arithmetic, including signaling
  NaNs, and validate explicit debt par values before comparing security metadata.
- Apply strict balance reconciliation to empty bank statements as well, while
  preserving the separate handling of investment-only statements.


0.9.3 (2025-09-10)
==================

- Better ofx spec compliance (#332)
- Add support for INVEXPENSE (#346)
- Conversion report now reports invest-lines too (#352)


0.9.2 (2024-11-25)
==================

- Get rid of build deprecation warnings (#322)

- Replace deprecated appdirs with platformdirs (#323)

- Switch to importlib.metadata from deprecated pkg_resources for plugin lookup (internal
  infrastructure update, #262)
- Fix invest transactions unit precision (#257)


0.9.1 (2023-09-16)
==================

- Make OFX output conform to DTD (#243).


0.9.0 (2023-08-07)
==================

- New `-c` (`--config`) option for `convert` command, allows to specify the
  configuration file to use (#235).
- Print the number of transactions in the output (#236).


0.8.0 (2021-09-06)
==================

- Support OFX CURRENCY and ORIGCURRENCY in statement lines. This allows plugins
  to add information about transaction currency to generated OFX statements.
- Add `--pretty` flag to `convert` command to produce nicely intented OFX files.

0.7.1 (2020-09-14)
==================

- Include PEP-561 marker into source code distribution


0.7.0 (2020-09-13)
==================

- Drop support for Python 3.4, 3.5, add support for Python 3.8
- Fixed naive end balance validation (#106)
- Modernize development environment (use pipenv, mypy, black)

0.6.5 (2020-06-09)
==================

- Added balance checks and improved generation of unique ids (#100, #104)


0.6.4 (2020-03-04)
==================

- Fix regression introduced in 0.6.3 - `edit-config` command stopped working.


0.6.3 (2020-02-13)
==================

- Fix config editing on Windows

0.6.2 (2020-01-20)
==================

- Better `EDITOR` environment variable handling for `edit-config` command
- Support Python-3.7
- API: type of StatementLine.date_user (date when user initiated transaction)
  will not be a string by default.
- API: More unique generated transaction ids (when one is not available from
  the statement file)

0.6.1 (2017-05-07)
==================

- Fix installation problem on python-3.5 (#55)


0.6.0 (2016-12-02)
==================

- Support for specifying account information for each parsed satatement
  line and translate it to BANKACCTTO aggregate in OFX.

- Command line option to display debugging information (--debug).

- Fix config file location for appdirs >= 1.3.0

0.5.0 (2013-11-03)
==================

- Plugins are now registered via setuptools' entry-points mechanism. This
  allows plugins to live in separate eggs and developed independently of
  ofxstatement itself. Plugins are registered as 'ofxstatement' entry points
  (#11).


- Command line interface changed: ``ofxstatement`` now accepts "action"
  parameter and few actions were added:

  * ``ofxstatement convert``: perform conversion to OFX
  * ``ofxstatement list-plugins``: list available conversion plugins
  * ``ofxstatement edit-config``: launch default editor to edit configuration
    file

- ``ofxstatement convert`` can be run without any configuration. Plugin name
  to use is specified using ``-t TYPE`` parameter in this case (#12).

- ``StatementLine`` supports more attributes, translated to OFX (#13):

  * ``refnum`` - translated to ``<REFNUM>`` in OFX.
  * ``trntype`` - translated to ``<TRNTYPE>`` in OFX.
