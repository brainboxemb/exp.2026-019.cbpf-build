# Source at the beginning of a native workflow's shell commands.
# workflow_name and workflow_paths are declared by that workflow.
# The shell records its actual exit code; no result is inferred from the job.
set -e
workflow_marker="$JOB_OUTPUT/reports/workflows/$workflow_name.txt"
mkdir -p "$JOB_OUTPUT/reports/workflows"
printf 'started\n%s\n' "$workflow_paths" > "$workflow_marker"
trap 'workflow_status=$?; trap - 0; printf "exit=%s\n" "$workflow_status" >> "$workflow_marker"; exit "$workflow_status"' 0
