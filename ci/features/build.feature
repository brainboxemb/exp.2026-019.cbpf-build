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
    Given the changed path is ci/src/cbpf_ci/model.py
    When the build is executed
    Then the executed tasks are ci-build, ci-unit, ci-bdd, library-build, library-test
    And the build passes

  Scenario: Library changes do not rebuild infrastructure
    Given the changed path is src/demo_library/__init__.py
    When the build is executed
    Then the executed tasks are library-build, library-test
    And the build passes

  Scenario: Failed infrastructure prevents dependent library work
    Given the build scope is all
    And ci-unit will fail
    When the build is executed
    Then the executed tasks are ci-build, ci-unit, ci-bdd
    And the build fails
    And library-build, library-test are blocked

  Scenario: Documentation changes require no software processes
    Given the changed path is README.md
    When the build is executed
    Then no tasks are executed
    And the build passes
