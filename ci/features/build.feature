Feature: Repository-local build behavior

  Scenario: Test infrastructure independently
    Given the build scope is ci
    When the build is executed
    Then the executed tasks are ci-build, ci-unit, ci-bdd
    And the build passes

  Scenario: Build the library independently
    Given the build scope is library
    When the build is executed
    Then the executed tasks are library-build, library-test
    And the build passes

  Scenario: Infrastructure changes require both packages
    Given the changed path is ci/ci_tools/model.py
    When the build is executed
    Then the executed tasks are ci-build, ci-unit, ci-bdd, library-build, library-test, docs-build
    And the build passes

  Scenario: Library source changes also regenerate its API reference
    Given the changed path is src/demo_library/__init__.py
    When the build is executed
    Then the executed tasks are library-build, library-test, docs-build
    And the build passes

  Scenario: Failed infrastructure prevents dependent library work
    Given the build scope is all
    And ci-unit will fail
    When the build is executed
    Then the executed tasks are ci-build, ci-unit, ci-bdd
    And the build fails
    And library-build, library-test, docs-build are blocked

  Scenario: Repository README changes require no build processes
    Given the changed path is README.md
    When the build is executed
    Then no tasks are executed
    And the build passes

  Scenario: Site documentation changes do not build software
    Given the changed path is ci/docs/index.md
    When the build is executed
    Then the executed tasks are docs-build
    And the build passes

  Scenario: Build documentation independently
    Given the build scope is docs
    When the build is executed
    Then the executed tasks are docs-build
    And the build passes

  Scenario: Ordinary library PR does not generate a site
    Given the named target is pr
    And the changed path is src/demo_library/__init__.py
    When the build is executed
    Then the executed tasks are library-build, library-test
    And the build passes

  Scenario: Full TEST preview includes the documentation site
    Given the named target is pr-full
    And the changed path is README.md
    When the build is executed
    Then the executed tasks are ci-build, ci-unit, ci-bdd, library-build, library-test, docs-build
    And the build passes

  Scenario: Documentation-only preview does not build software
    Given the named target is pr-docs
    And the changed path is src/demo_library/__init__.py
    When the build is executed
    Then the executed tasks are docs-build
    And the build passes
