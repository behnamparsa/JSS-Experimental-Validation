# R1 correction audit for ranks 14–16

The [primary index](../run_index.csv) has 11 first attempts for these three projects. Eight passed verification. Three stopped during SDK setup before any tests ran. The five follow-up workflows below have separate run IDs and remain outside the [study registry](../../run_registry.csv). The workflow links cover the January 2, 2027 batch.

## Failed setups and full follow-ups

| Project | Style | Original failure | Image-only fix, setup failed | Verified correction | Correction audit |
|---|---|---|---|---|---|
| AntennaPod | Custom | [53314341595](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53314341595) | — | [53316988288](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53316988288) | [Record](antennapod/53316988288.json) |
| AmazeFileManager | GMD | [53314131973](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53314131973) | [53315498581](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53315498581) | [53316582578](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53316582578) | [Record](amazefilemanager/53316582578.json) |
| AmazeFileManager | Custom | [53314273724](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53314273724) | [53315528149](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53315528149) | [53316604009](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53316604009) | [Record](amazefilemanager/53316604009.json) |

The channel 3 emulator and system image need SDK licence handling on the runner. The original Custom setup could skip packages while returning a successful SDK command. AmazeFileManager GMD first reported an unaccepted image licence. After the [2c0ec77](https://github.com/behnamparsa/JSS-Experimental-Validation/commit/2c0ec77f272b09ab1d54f68e6934290a62015036) image fix, GMD still stopped in device setup, and Custom explicitly reported the missing emulator.

The verified corrections provision and check both components inside the same instrumentation step. See [d4a9071](https://github.com/behnamparsa/JSS-Experimental-Validation/commit/d4a90715a04512621ad63bb46f82d727a3c44d1f) for AmazeFileManager and [c0c5f6e](https://github.com/behnamparsa/JSS-Experimental-Validation/commit/c0c5f6e370afe6c3ef44e4a9fd61143481d71bed) for AntennaPod. Each workflow uses the original [source revision, test suite, variant and API](../../../blocks/plan.json).

## Verified workloads and timings

Each row links to a full workflow and its audit. The job span runs from the first active job start to the last active job end. The invocation is the “Run instrumentation tests” step, including any provisioning inside that step. Neither column includes time waiting for the project queue. A correction is a separate observation. Keep setup failures in any first-attempt reliability calculation.

| Project | Style | Run | Record | Passed | Skipped | Job span (s) | Invocation (s) |
|---|---|---|---|---:|---:|---:|---:|
| ConnectBot | Community | [53314318070](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53314318070) | [Primary](../connectbot/53314318070.json) | 29 | 0 | 434 | 373 |
| ConnectBot | Custom | [53314027425](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53314027425) | [Primary](../connectbot/53314027425.json) | 29 | 0 | 717 | 658 |
| ConnectBot | GMD | [53314432608](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53314432608) | [Primary](../connectbot/53314432608.json) | 29 | 0 | 514 | 448 |
| ConnectBot | Firebase | [53314210862](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53314210862) | [Primary](../connectbot/53314210862.json) | 29 aggregate | 0 | 359 | 228 |
| AntennaPod | Community | [53314104494](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53314104494) | [Primary](../antennapod/53314104494.json) | 59 | 3 | 563 | 237 |
| AntennaPod | Custom | [53316988288](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53316988288) | [Correction](antennapod/53316988288.json) | 59 | 3 | 494 | 220 |
| AntennaPod | GMD | [53314249545](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53314249545) | [Primary](../antennapod/53314249545.json) | 59 | 3 | 511 | 234 |
| AntennaPod | Firebase | [53314450802](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53314450802) | [Primary](../antennapod/53314450802.json) | 59 aggregate | 3 | 541 | 187 |
| AmazeFileManager | Community | [53314365321](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53314365321) | [Primary](../amazefilemanager/53314365321.json) | 106 | 0 | 513 | 346 |
| AmazeFileManager | Custom | [53316604009](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53316604009) | [Correction](amazefilemanager/53316604009.json) | 106 | 0 | 486 | 417 |
| AmazeFileManager | GMD | [53316582578](https://github.com/behnamparsa/JSS-Experimental-Validation/actions/runs/53316582578) | [Correction](amazefilemanager/53316582578.json) | 106 | 0 | 469 | 405 |

Test names, execution counts and expected skips match across eligible styles within each project. Local verdicts were checked against JUnit XML and the original source identities against the pinned test trees. Firebase reported aggregate pass totals with unknown individual pass statuses. ConnectBot and AntennaPod each used one Firebase ARM virtual device. Local runs used x86_64.

All three AntennaPod emulator logs start at 62 tests and end with a console total of 65. The JUnit reports each contain 62 distinct cases, with 59 passes and the same three planned skips. Counts above use the case records.

AmazeFileManager runs 53 methods in each of FdroidDebug and PlayDebug. Its Firebase style is excluded because it would require two verified APK pairs per slot.

[First-attempt progress](../progress.md) · [Plan and exclusions](../../../blocks/plan.json) · [Deferred projects](../../../blocks/deferred.json)
