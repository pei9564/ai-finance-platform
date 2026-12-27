# ASUS K3s deployment and GPU checks

From a checkout with origin pointing at this repository, run on the GPU node.
The default namespace is finance. For root-owned K3s config use
`sudo -v` and append `KUBECTL="sudo k3s kubectl"` to the make commands.

* `make k8s-verify` checks the deployment branch, both Flux reconciliations,
  the completed Job, single-replica rollouts, imageID, EndpointSlices, UI
  and API over loopback port forwards. It does not submit work. This
  targets the current K3s layout where imageID contains the published digest.
* For an explicit write test install the locked browser dependency with
  `(cd e2e && npm ci && npx playwright install chromium)`. Run
  `make k8s-smoke-stt` on an idle NVIDIA node. It includes the read-only checks.
  Requires Node 20+, Python 3.10+, git, stdbuf, nvidia-smi pmon and readable
  host /proc cgroups. It is intentionally separate from unattended deployment.

The 16-second mono WAV in scripts/validation/fixtures is original synthetic speech
generated using eSpeak NG en-us at 138 wpm. The script uploads it in English
with batch size 1 through headless Chromium. Expected speech follows.

> Welcome to the financial report. The stock market opened higher today.
> Our company sells computers and software around the world. Sales increased
> by twenty percent. Thank you for listening to the financial report.

The current worker uses queue.Queue and persists jobs in PostgreSQL.
A unique topic prevents a cached job from being reused. The test requires
Worker logs for that job, a CUDA-configured worker and nonzero sampled SM
activity for its Pod during the test. Sampling can miss short bursts and
cannot attribute concurrent GPU work in the same Pod. Run with no other
requests. Missing samples fail the check. UI text must match the job API,
the database hash and at least four distinct keywords.

A successful run ends with GPU SMOKE PASS. Failures exit nonzero. The UI
wait is 180 seconds by default. A finished test job and its transcript are
deleted through the API after checking job identity. A running job, lost
connection or interrupted browser may leave a test entry. Inspect the logged
job ID and unique smoke- topic in the task list before deleting only that
entry after completion. Never prune all jobs for this test.
