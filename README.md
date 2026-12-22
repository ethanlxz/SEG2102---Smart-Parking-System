# Smart parking updates in MongoDB

SEG2102 Database Management Systems research project. Each bay produces one occupancy reading per simulated second. The experiment measures the cost of keeping a vacancy display both correct and recently confirmed. The Word report follows the supplied IEEE draft.

## Run the demonstration on this Windows machine

From the project directory in PowerShell, use the virtual environment already created here.

```powershell
.\.venv\Scripts\python.exe -m parking.demo
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The demo starts a temporary, authenticated MongoDB instance bound to localhost, replays a bay becoming occupied and then free, and queries it with a read-only account. Watch the display change to `unknown` after the sensor stops sending. At second 61 a resumed reading can still be suppressed because the quiet heartbeat is due at second 74. The display stays unknown until the gateway issues a new confirmation. Each invocation creates its own database and shuts it down on exit.

## Set up another machine

Use 64-bit Python 3.12 and MongoDB Community Server 8.0.12 to match the recorded experiment. Extract the Community Server archive and set `MONGOD` to the path of its executable. A local Windows copy at `.local/bin/mongod.exe` and a `mongod` on PATH also work. The simulation and regression suite run independently of the database executable. [MongoDB Community downloads](https://www.mongodb.com/try/download/community)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-report.txt
$env:MONGOD = 'C:\path\to\mongodb\bin\mongod.exe'
.\.venv\Scripts\python.exe -m parking.demo
```

For the experiments alone, install `requirements.txt`. On macOS or Linux use `python3.12 -m venv .venv` and `.venv/bin/python`. Optional activation in PowerShell is `.\.venv\Scripts\Activate.ps1`. All commands here also work with an unactivated venv. The venv and portable database executable are machine-local.

## Reproduce the results

Each command below runs from the repository root. The default output locations contain the recorded coursework evidence. Use the benchmark’s `--output` or the simulator’s `--output` to keep a separate rerun.

```powershell
.\.venv\Scripts\python.exe -m parking.simulate
.\.venv\Scripts\python.exe -m parking.benchmark
.\.venv\Scripts\python.exe -m parking.benchmark --slots 100 --seconds 600 --probabilities 0.01 --output results/overlap
.\.venv\Scripts\python.exe -m parking.figures
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

To rebuild the Word report, supply the original smart-parking draft. This command derives the measured tables and figures from the recorded runs. Supply `--repository` with your group's actual public URL after publication.

```powershell
$template = (Get-ChildItem "$env:USERPROFILE\Downloads" -Filter 'SEG2102*IEEE*Template.docx').FullName
.\.venv\Scripts\python.exe -m parking.report --template "$template"
```

## Verification run and Google report figures

The linked coursework report uses a fresh set of 60 live trials under `results/verification`. The original trial logs remain under `results/live` and `results/overlap`. The two runs share deterministic counts and have separate timing measurements. Run these commands from the project directory to rebuild the evidence used in the Google Doc.

```powershell
.\.venv\Scripts\python.exe -m parking.simulate --output results/verification/simulation.csv
.\.venv\Scripts\python.exe -m parking.benchmark --output results/verification/live
.\.venv\Scripts\python.exe -m parking.benchmark --slots 100 --seconds 600 --probabilities 0.01 --output results/verification/overlap
.\.venv\Scripts\python.exe -m parking.demo | Tee-Object -FilePath results/verification/demo.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v 2>&1 | Tee-Object -FilePath results/verification/unit-tests.txt
.\.venv\Scripts\python.exe -m parking.verification_figures
```

The six numbered report figures cover the data path, evaluation procedure, workload and heartbeat sensitivity, freshness and replay throughput, the nine matched-server metrics, and the observed outage timeline. Their plotted inputs are the [simulation](results/verification/simulation.csv), [short grid](results/verification/live/runs.csv), [matched trace](results/verification/overlap/runs.csv) and [timestamped display queries](results/verification/demo.txt). The [regression log](results/verification/unit-tests.txt) and [database integrity checks](results/verification/live/integrity.json) record the test outcomes.

### Execution screenshots

These browser screenshots show the PowerShell transcripts from a fresh run in the project venv. The original report timing data are identified separately in the benchmark screenshot because runtime varies across runs. The captured output is also available as text for the [demo and tests](results/screenshots/demo.txt), [simulation](results/screenshots/simulation.txt), and [MongoDB benchmark](results/screenshots/mongodb.txt).

**MongoDB demo and regression tests.** The read-only display withdraws the expired vacancy, then shows it as free after a new confirmation. All seven tests pass.

![Captured demo output showing the vacancy expire and recover, followed by seven passing tests](results/screenshots/demo.png)

**Simulation.** The regenerated CSV matches the report dataset byte for byte. At 1,000 bays and 1% turnover, adaptive updates send 26,551 requests, retain all 6,050 transitions and produce zero age-target violations.

![Captured simulation output showing matching hashes and policy metrics for 1,000 bays](results/screenshots/simulation.png)

**Live MongoDB benchmark.** The fresh run checks 48 short-grid trials. The command below the run displays the saved 100-bay measurements used in report Table II, including the drop from 60,000 to 2,640 document modifications per run.

![Captured benchmark output showing the four policies verified and the report's matched trace metrics](results/screenshots/mongodb.png)

### Results graphs used in the report

![Report figure comparing request savings across capacities and the quiet heartbeat intervals](results/verification/figures/load-sensitivity.png)

![Report figure comparing freshness violations and short-grid replay throughput](results/verification/figures/tradeoff.png)

![Report figure comparing nine measured MongoDB metrics across the four policies on the matched trace](results/verification/figures/matched-performance.png)

![Report figure showing the observed confirmation age and display state during a sensor outage](results/verification/figures/outage.png)

## Experiments and evidence

| Question | Comparison | Evidence |
| --- | --- | --- |
| How many update requests can be avoided? | Four policies × three capacities × three turnover rates, plus two sensitivity runs. Each trace lasts 600 simulated seconds. | [Simulation counts and age checks](results/simulation.csv) |
| How does each policy affect database work? | 8 and 24 bays × 1% and 10% per-second turnover × four policies × three repeats, each covering 120 simulated seconds. | [48 individual runs](results/live/runs.csv), [means and sample SDs](results/live/summary.csv) |
| Do simulated counts hold on the database? | The same 100-bay, 600-second, 1% trace in both experiments. Four policies × three repeats. | [12 matched runs](results/overlap/runs.csv), [summary](results/overlap/summary.csv) |
| Can the database and display preserve integrity? | Real role-based reads and writes, malformed update, conflicting sequences, retry, fresh-snapshot restart and expiry during silence. | [Live check outcomes](results/live/integrity.json), [test implementation](parking/benchmark.py) |
| What was run? | Versions, host, cache, client pool, write concern, process CPU and desktop-load caveat. | [Environment](results/live/environment.json), [source](parking/) |

### Interpret the findings

In the 1,000-bay, 1% simulation, periodic processing sent 600,000 requests. Change-only sent 7,050, fixed-60 sent 13,858, and adaptive sent 26,551. Both fixed and adaptive reached a maximum age of 59 seconds, but fixed exceeded the tighter active target on 95,067 bay-seconds. Adaptive had zero violations. The extra 12,693 requests bought faster confirmation immediately after a transition.

The live 100-bay replay checks a different scale. Every run reconciles returned `modified_count`, transition count and each bay's final state, sequence, confirmation time and change time. Changes to confirmation metadata count as document modifications even when occupancy stays the same. Counts are reproducible. Timing varies with hardware and concurrent activity.

### Workload and policy definitions

Bay IDs start at one. Each is initially free with its ID as its generator seed. For each subsequent second, compute `x = (1664525*x + 1013904223) mod 2^32` and flip the bit when `x / 2^32 < p`. Increasing capacity reuses the smaller trace as a prefix of bay IDs. The trace models independent-looking state flips and synchronized initialization. It has no physical sensor or network delay.

| Policy | When it persists an observation |
| --- | --- |
| Periodic | Every accepted sensor reading. |
| Change only | Initialization and every observed Boolean transition. |
| Fixed 60 s | Initialization, every transition and a heartbeat after 60 seconds since the last confirmation. |
| Adaptive | Initialization and every transition. For the 30 seconds following a transition, the heartbeat interval is 10 seconds. Otherwise it is 60 seconds. Initialization starts quiet. |

A single process owns each bay stream. The live writer checks the expected previous persisted sequence in the update filter. It advances local confirmed state after an acknowledgement. Suppressed inputs still advance the in-memory sequence watermark. After restart, the source must supply a fresh snapshot beyond all pre-restart messages. Calling `restore` by itself only reconstructs persisted state. Observations lost while the sensor was offline cannot be reconstructed from a snapshot.

### Reading the timing CSVs

- `runtime_s` covers accelerated serial gateway replay. Trace generation, setup and final verification reads are outside this interval.
- `events_s` counts all input readings. `writes_s` counts database update requests. Neither is a forecast of maximum production capacity.
- `write_p50_ms`, `write_p95_ms` and `transition_p95_ms` use the nearest-rank quantile of gateway receipt to journal acknowledgement. `read_p95_ms` measures warm, post-replay point reads. An empty transition percentile means the trace had no transitions.
- `mongod_cpu_pct_one_core` is 100 × process CPU seconds / replay wall seconds. Very short trials may fall below the OS CPU clock resolution. CPU percentages do not establish power or disk savings.
- `target_violations` counts simulated bay-seconds exceeding 10 seconds during the active window or 60 seconds otherwise. The validator compares raw stored occupancy to ground truth. The display separately withdraws an expired record, yielding `unknown`.
- Summary SDs are sample standard deviations across repeated runs of the same trace. The three repeats capture run-to-run timing variation. They do not sample three independent car parks.

### Group handoff

The local Word file is under `report/`. The public source package excludes the private report, template, signed material, virtual environment and database binary. The report builder reads group details from the supplied local template. Before submission the group should check permitted use and disclosure of assistance, verify the write-up against its own work, enter actual contributions, add its repository URL and complete any declaration it can truthfully make.

