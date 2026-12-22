Feature: Explicit CI jobs
  Scenario: Run one requested workflow
    Given a job selecting the workflow tests
    When the request is resolved
    Then only the workflow tests is selected

  Scenario: Reject an unknown workflow
    Given a job selecting the workflow missing
    When the request is resolved
    Then the request is rejected

  Scenario: Separate merge from job execution
    Given the owner requests /ci merge 42 aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa apply
    When the command is parsed
    Then the command action is merge

  Scenario: Verify integrated DEV on request
    Given the owner requests /ci job dev aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
    When the command is parsed
    Then the command action is job
