# Controlled performance comparison

Purpose: measure the effect of worker count without conflating it with
different runner queue times or repeated dependency installations.

1. Prepare the environment once. Keep the same clean Git revision and runner.
2. Execute both full build scopes for every pair. Alternate the order:
   1/2, 2/1, 1/2.
3. Save every normal run report, wheel, log and test report independently.
4. Calculate median execution time for each worker count only when all
   samples passed with the same revision and full scope.

The comparison uses a warm working tree and installed tools. It does not
measure cold provisioning, runner allocation or cache invalidation. The
dummy workload is deliberately small; results cannot predict CAD workloads.
Do not enable repeated performance measurements for ordinary development PRs.

```bash
python -m ci prepare --output ci/_output/setup
python -m ci benchmark --repeat 3
```
