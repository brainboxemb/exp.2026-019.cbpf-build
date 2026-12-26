Feature: Explicit CI jobs
  @verifies.job-01
  @verifies.job-02
  Scenario: Execute only the requested workflow and retain its result
    Given a checkout with a job selecting the workflow tests
    When the job is executed through the native adapter
    Then only the workflow tests is invoked and reported

  @verifies.job-01
  Scenario: Reject an unknown workflow before execution
    Given a checkout with a job selecting the workflow missing
    When the job is executed through the native adapter
    Then no workflow is invoked and the retained job reports failure

  @verifies.uc03-02
  @verifies.sys01-10
  @verifies.sys03-05
  @verifies.merge-01
  Scenario: Merge a verified PR to DEV without starting another job
    Given an open DEV pull request with current successful build evidence
    When the owner submits /ci merge 42
    Then the inspected head is squash merged without dispatching a job

  @verifies.uc03-02
  @verifies.sys03-01
  @verifies.merge-01
  Scenario: Check a verified PR without merging
    Given an open DEV pull request with current successful build evidence
    When the owner submits /ci merge 42 check
    Then the inspected head is reported as eligible without merging or dispatching a job

  @verifies.uc03-02
  @verifies.merge-01
  Scenario: Refuse a merge with stale build evidence
    Given an open DEV pull request with stale successful build evidence
    When the owner submits /ci merge 42
    Then the command fails without merging or dispatching a job

  @verifies.commands-06
  @verifies.sys01-10
  Scenario: Request integrated DEV and execute its standard job
    Given a checkout with a job selecting the workflow tests
    When the owner submits /ci job dev
    Then the current DEV revision is dispatched using the standard job
    When the requested DEV job is executed through the native adapter
    Then only the workflow tests is invoked and reported
