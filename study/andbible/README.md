# AndBible controlled repetitions, version 1

## Starting point

Use only the workflows named **AndBible study** for measurement. Keep the four feasibility pilots separate. The previous Firebase workflow built APKs and its test ran later in Cloud Shell. The three earlier emulator pilots used no shared Gradle cache.

Use the [upstream workflow at the selected source commit](https://github.com/AndBible/and-bible/blob/f2d85453c5801d9464fcd9bad959bd3b418a1fe0/.github/workflows/run-tests.yml) as the reference for the four new workflows. Community is the native execution style. Each workflow checks out that same source and submodules. No test source edits or test filters are applied.

## Connection check

1. Install the four new workflow files and the helpers in this directory on the validation repository's default branch. Keep the pilot files intact.
2. Run the separate Cloud Shell setup once. Copy its single JSON output line to the repository Actions variable named `JSS_FTL_CONFIG`. It contains only the project ID, project number and bucket name. Never put a private key, password or access token in this variable.
3. After IAM propagation, sign in to GitHub as the repository owner. In Actions, select **AndBible study - Firebase** and **Run workflow**. Choose `main` and `check`. Only the Firebase job should run. Its last check must confirm device availability and read access. This dispatch skips the APK build and submits no test. It cannot confirm write permissions, quota, or a billable execution.
4. Do not use **Re-run jobs**. Dispatch a fresh run for each assigned repetition. The workflow gates accept only the owner's first attempt on main. Check that the jobs actually ran.

## Execution order

Use one dispatch at a time, letting it finish before starting the next. Keep the controller commit and setup fixed through all three blocks. This order was generated before data collection by shuffling Community, Custom, GMD and Firebase once per block with Python's Random seeded with the numeric repository ID 1520753923. Each slot uses the same source and API level. A repetition is a technical replicate within one repository.

| Slot | First | Second | Third | Fourth |
| --- | --- | --- | --- | --- |
| R1 | Community | GMD | Firebase | Custom |
| R2 | GMD | Firebase | Custom | Community |
| R3 | Firebase | Community | Custom | GMD |

Record every attempt, including failures. Avoid dropping a failed test or substituting a successful repeat. If the protocol changes, record the deviation and assess affected comparisons before continuing. Do not mix pilot or connection checks into the 12 planned measurements.

## Fidelity and timing

- The upstream parallel unit-test job downloads encrypted modules using upstream-only secrets on a cold cache. It is omitted for every style. All four reproduce the instrumentation work only. Whole-run times and shares from these runs do not represent the original two-job workflow.
- Each style uses the same project revision, standardGoogleplayDebug variant, JDK 17, Node 24, Ubuntu latest, API 31 and full test workload. The reference has 20 DatabasePatchingTests methods and one skipped MainBibleActivityTests class. Check the actual identities for each repetition. The scripts preserve failures and mark inconsistent reports for review.
- The original Gradle cache paths and cleanup are retained. Keys are isolated per style. R1 is expected to be cold and later repetitions may be warm. Compare within block, inspect actual hits and runner image versions and flag imbalances. No emulator image cache is added.
- Community uses the original wrapper and settings. Custom provisions an AOSP Pixel 3 directly. GMD configures the existing managed device using an invocation-scoped init script. The three GitHub emulators target x86_64. Firebase uses MediumPhone.arm on ARM64 with English locale and portrait orientation. Interpret results as comparisons of implemented configurations. Device hardware is not identical.
- Firebase builds the app and instrumentation APKs in an unprivileged job. A separate runner obtains short-lived Google credentials, verifies the pair for this run and submits one matrix. This separation keeps the upstream project code out of the cloud-authorized job. It adds artifact transfer and a job handoff. Record both jobs, including the intervening wait. The remote step includes upload, queueing, device work and result processing. It excludes APK assembly. Preserve original step boundaries and distinguish this step from a wrapper that bundles setup and build.
- For an additional elapsed-time comparison spanning those activities, define the start as the start of the first style-specific preparation step (KVM or APK assembly) and the end as completion of **Run instrumentation tests**. Report the Firebase handoff and any cache save on that path separately. Treat this as a supplementary implementation interval. Keep the study's original job and step decomposition separately. No claims about historical push or pull-request outcome rates follow from manual dispatches.

## Evidence and recovery

- Each Firebase repetition reserves a unique slot in private storage immediately before submission. It requests one virtual device with a five-minute device timeout and zero flaky-test retries. A repeated slot, token failure or ambiguous submission requires inspection of the existing run and Test Lab history. Never clear a reservation just to retry. If an upload or result check fails, first check whether a matrix was created. Raw results are under `results/andbible/v1/<slot>/<run_id>-1/`. Keep the reservation under `locks/`.
- Public repository artifacts may be visible to others. They include debug APKs for one day and study evidence for 30 days. Archive the evidence promptly. Only the private bucket stores raw Firebase results, scheduled for deletion after 30 days. Keep a separate private copy of raw results needed for the study before expiry.
- Save the Actions run URL and evidence artifact for each measurement. The Firebase report records the matrix ID, execution ID, device and case list when available. Unknown per-case statuses stay unknown. A successful aggregate alone never substitutes for the identity check.
- From the repository root run `python3 study/andbible/export_run.py RUN_ID`, replacing the placeholder with the completed run ID from the URL after `/runs/`. Multiple numeric IDs can be given separated by spaces. On Windows use `py -3` if needed. This read-only GitHub export builds a local index and job/step snapshots under `data/extension/andbible-v1/`. It does not download artifacts. Keep a separate inclusion log keyed by run ID. The generated index defaults to pending review and never overwrites the original pilot registry.

## Reference

[Firebase Test Lab IAM](https://firebase.google.com/docs/test-lab/android/iam-permissions-reference) · [Test Lab CLI](https://docs.cloud.google.com/sdk/gcloud/reference/firebase/test/android/run) · [Google Cloud federation](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines)
