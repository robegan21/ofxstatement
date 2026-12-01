# Development workflow

Use Red–Green TDD for every behavior change:

1. Add or update a focused regression test before changing implementation.
2. Run it and confirm it fails for the intended missing behavior or defect.
   Collection, setup, dependency, and environment failures do not count as Red.
3. Implement the smallest appropriate fix, then run the regression and relevant
   existing tests until Green. Refactor only while keeping the tests green.
4. Before committing, run the full test suite, `black --check setup.py src`, and
   `mypy src`. Record the Red and Green results accurately.

Preserve existing plugin behavior by default. Cover compatibility explicitly;
leave bank-specific formats and conventions to plugins. Keep commits granular.
Pure documentation changes do not require artificial behavior tests.
