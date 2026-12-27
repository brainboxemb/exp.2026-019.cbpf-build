Feature: Explicit CI jobs
  @verifies.job-01
  @verifies.job-02
  Scenario: Execute only the requested workflow and retain its result
    Given a checkout with a job selecting the workflow ci-pytest
    When the job is executed through the native adapter
    Then only the workflow ci-pytest is invoked and reported

  @verifies.job-01
  Scenario: Reject an unknown workflow before execution
    Given a checkout with a job selecting the workflow missing
    When the job is executed through the native adapter
    Then no workflow is invoked and the retained job reports failure

  @verifies.uc03-01
  @verifies.sys04-01
  Scenario: Refuse a closed PR job
    Given a committed checkout for an open PR
    And the PR is closed
    When the owner submits /ci job pr 42
    Then the PR job request is refused without dispatch

  @verifies.uc03-01
  @verifies.sys04-03
  Scenario: Refuse a changed PR revision
    Given a committed checkout for an open PR
    And the PR head has changed
    When the owner requests the previous PR revision
    Then the PR job request is refused without dispatch
