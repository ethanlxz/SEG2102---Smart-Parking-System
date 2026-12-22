"""Update the supplied SEG2102 Word draft using the saved evidence package."""
import argparse
from copy import deepcopy
import csv
import json
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.shared import Inches, Pt

DATA = Path("results")
POLICIES = ("periodic", "change", "fixed", "adaptive")
LABEL = ("Periodic", "Change only", "Fixed 60 s", "Adaptive")


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def replace(paragraph, text):
    runs = paragraph.runs
    if not runs:
        paragraph.add_run(text)
        return
    runs[0].text = text
    for run in runs[1:]:
        run.text = ""


def table_values(table, data):
    while len(table.rows) < len(data):
        table._tbl.append(deepcopy(table.rows[-1]._tr))
    for row, values in zip(table.rows, data, strict=True):
        for cell, text in zip(row.cells, values, strict=True):
            replace(cell.paragraphs[0], str(text))
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))


def picture(paragraph, filename, width):
    paragraph.clear()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.add_run().add_picture(str(DATA / "figures" / filename), width=Inches(width))


def build(template, output, repo):
    doc = Document(template)
    p = doc.paragraphs
    if len(p) != 111 or len(doc.tables) != 7 or p[64].text != "IV. RESULTS AND DISCUSSION":
        raise ValueError("Use the original SEG2102 Smart Parking IEEE Research Report Template.")
    sim = read_csv(DATA / "simulation.csv")
    center = {r["policy"]: r for r in sim if (r["slots"], r["probability"], r["quiet"]) == ("1000", "0.01", "60")}
    overlap = {r["policy"]: r for r in read_csv(DATA / "overlap/summary.csv")}
    small = read_csv(DATA / "live/summary.csv")
    trials = read_csv(DATA / "live/runs.csv") + read_csv(DATA / "overlap/runs.csv")
    meta = json.loads((DATA / "overlap/environment.json").read_text())
    if len(trials) != 60 or len(small) != 16 or len(overlap) != 4:
        raise ValueError("The report expects the complete 48-run and 12-run experiments described in README.md.")
    for row in overlap.values():
        expected = next(r for r in sim if (r["slots"], r["probability"], r["policy"], r["quiet"]) ==
                        ("100", "0.01", row["policy"], "60"))
        if float(row["modified_mean"]) != int(expected["requests"]):
            raise ValueError("Measured modifications differ from simulated requests.")
    names = [row.cells[0].text.strip() for row in doc.tables[0].rows[1:]]
    for i, name in enumerate(names, 1):
        for j in (2, 3):
            replace(doc.tables[0].rows[i].cells[j].paragraphs[0], "")
        author = doc.tables[1].rows[0].cells[i-1].paragraphs[0]
        replace(author, author.text.replace(f"[Author {i}]", name).replace("\n[Student email]", ""))
        group = doc.tables[-1].rows[i].cells
        replace(group[0].paragraphs[0], name + " (" + doc.tables[0].rows[i].cells[1].text + ")")
        for cell in group[1:]:
            replace(cell.paragraphs[0], "")
    # The input includes a signature. A new research draft requires a fresh group decision.
    replace(p[5], "Academic Honesty Acknowledgement (unsigned)")
    adaptive, periodic = overlap["adaptive"], overlap["periodic"]
    def fmt(row, key, decimals=1):
        return f"{float(row[key]):,.{decimals}f}"
    def pm(row, metric, decimals):
        return fmt(row, metric+"_mean", decimals) + " ± " + fmt(row, metric+"_sd", decimals)
    def rate(n, probability):
        row = next(r for r in small if r["slots"] == str(n) and r["probability"] == str(probability) and r["policy"] == "adaptive")
        return fmt(row, "events_s_mean", 0)
    late = sum(int(r["transitions_over_1s"]) for r in trials)
    total = sum(int(r["transition_count"]) for r in trials)
    texts = {
        8: "Group review copy. Confirm contributions, permitted assistance and the declaration before signing.",
        11: "Abstract—A parking sensor can report the same vacancy for minutes. Writing every reading confirms that the sensor is alive, while writing changes alone leaves the age of a vacancy unbounded during silence. Prior parking, filtering and freshness studies motivate a policy that forwards every transition and confirms recently changed bays more often. We evaluated simulated request demand, measured MongoDB performance and tested record integrity. Across 600,000 readings from 1,000 bays at 1% turnover per second, adaptive updates needed 26,551 requests, preserved all 6,050 transitions and kept confirmation age within the 10-second active and 60-second quiet targets. A fixed 60-second heartbeat needed 12,693 fewer requests but exceeded the active target on 95,067 bay-seconds. In three journal-acknowledged MongoDB replays of a 100-bay trace, adaptive processing modified 2,640 records per run against 60,000 for periodic updates. The benefit is a lower write load under an explicit freshness requirement.",
        25: "RQ1 asks how many requests each policy generates and how many documents MongoDB modifies. RQ2 asks how capacity and turnover affect input throughput, write latency and server CPU. RQ3 asks whether each transition reaches the stored state, whether confirmations remain timely and how the gateway handles stale input after restart. The experiment models current occupancy and a read-only availability query. Reservations, vehicle identification and prediction fall outside its scope.",
        42: "Figure 1 shows the data path. The parking_slots collection stores one document per bay, keyed by _id. Boolean occupied and UTC dates lastConfirmedAt and lastChangedAt distinguish evidence of life from a state transition. The integer lastAcceptedSequence identifies the most recent persisted reading. A conditional updateOne changes these fields atomically [21]. A relational table keyed by bay could express the same state. The document model makes each bay the unit of validation, update and point lookup. An append-only history would answer audit questions but add writes outside this experiment.",
        43: "Fig. 1. Data path for a single bay.",
        49: "At observation time t, let c be the last confirmation and d the last transition. Set H to 10 seconds when d exists and t − d ≤ 30, and to 60 seconds otherwise. Send an update on initialization, on a transition, or when t − c ≥ H. Advance c only after acknowledgement. A heartbeat preserves d.",
        50: "One gateway owns each bay’s ordered stream. It rejects sequences at or below the highest seen, including suppressed readings. Each update must match the expected persisted sequence. After an ambiguous acknowledgement, an identical document confirms an exact retry. A recovering gateway loads the record and requests a current snapshot whose sequence exceeds all pre-restart messages before resuming delivery. The experiment supplies this snapshot explicitly.",
        53: f"Two experiments used MongoDB {meta['mongodb']}, PyMongo {meta['pymongo']} and Python {meta['python']} on Windows with {meta['logical_cpus']} logical CPUs and {meta['ram_gib']:.1f} GiB RAM. The short grid crossed 8 and 24 bays with 1% and 10% turnover for 120 seconds. A 100-bay, 600-second replay at 1% matched a simulation cell. Each policy ran three times per cell in rotated order. One serial client used a pool limit of one and requested journal acknowledgement (w=1, j=true). Setup, trace generation and verification reads were outside the timed replay. Desktop background load was uncontrolled.",
        57: "Input throughput divides all sensor readings by wall time. Write throughput counts only database requests. A write timer spans gateway receipt through acknowledgement. We use nearest-rank p50 and p95 and report each run separately. Server CPU is the process CPU-time increment divided by elapsed wall time (100% equals one core). Short runs magnify CPU clock quantization. Physical disk traffic was unmeasured.",
        58: "At each simulated second the validator compares the stored bit to the generated bit, counts missed transitions and tests confirmation age against the current target. Live trials reconcile transition and modification counts with the simulation, then read back every bay’s final state, sequence and timestamps. Point-read latency is measured after replay. The one-second deadline starts at gateway handling and excludes sensor transport and queueing.",
        60: "A fresh loopback-only server requires authentication. A setup account creates the schema and seeds the bays. A custom gateway role can find and update parking_slots. The display role can only find records. Validation rejects non-Boolean occupancy. Credentials are generated per instance. The experiment uses local TCP without TLS. Deployment across a network would require transport protection and independent credential management.",
        62: "Fig. 2. Paired evaluation procedure.",
        66: "Figure 2 separates simulated age and correctness checks from physical server measurements. Table II gives the 1,000-bay demand and freshness results. Table III measures the smaller 100-bay trace on MongoDB. Table IV shows how the request reduction changes with capacity. Every trace starts with all bays free.",
        67: "TABLE II. SIMULATED DEMAND AND FRESHNESS AT 1,000 BAYS AND 1% TURNOVER",
        68: "TABLE III. MONGODB AT 100 BAYS AND 1% TURNOVER (MEAN ± SAMPLE SD, THREE RUNS)",
        69: "TABLE IV. SIMULATED REQUEST REDUCTION AT 1% TURNOVER",
        72: "S3 sent 1,000 initial states, 6,050 transitions and 19,501 heartbeats. It avoided 573,449 periodic requests. S2 saved the heartbeat cost, but at least one bay went 599 seconds without confirmation. Every policy retained all transitions under ordered delivery. Freshness distinguished the policies even when occupancy agreement was perfect.",
        77: f"At 1% turnover S3 retained a 95.57–95.61% simulated reduction across capacities. Yet all 10,000 bays still wrote in the opening second of the largest run. On the 24-bay server test, adaptive throughput fell from {rate(24,.01)} to {rate(24,.1)} readings/s as turnover rose from 1% to 10% (Fig. 3b). More readings required a database round trip. At 100 bays, adaptive write p95 averaged {fmt(adaptive,'write_p95_ms_mean',2)} ms versus {fmt(periodic,'write_p95_ms_mean',2)} ms for periodic. Faster trace completion need not imply a faster individual write.",
        81: "The accompanying package includes the generator, four policies, authenticated MongoDB setup, regression tests, version manifests, raw trial CSVs, summary tables and figure scripts. README.md gives the venv commands for both experiments. " + ("Public repository: " + repo if repo else "Public repository link: [group to supply after publication]."),
        84: f"RQ1: Adaptive updates removed 95.57% of simulated requests at 1,000 bays and 95.60% of actual document modifications at 100 bays. RQ2: In the 100-bay replay the adaptive policy processed {fmt(adaptive,'events_s_mean',0)} input readings/s against {fmt(periodic,'events_s_mean',0)} for periodic updates. The three repetitions describe this host. RQ3: The adaptive simulation met both freshness targets and preserved every transition. The fixed heartbeat costs less when recent movement carries no extra urgency, consistent with the context-sensitive valuation of updates in [17]–[20].",
        86: "Independent flips omit arrival waves, sensor misclassification and correlated departures. The live writer is serial and runs without network delay. Read timings use warm point lookups after replay, and three timings cannot establish a population tail. Replay timestamped field observations, vary concurrent gateways with disjoint bay ownership and repeat under controlled network delay. A source that can issue fresh snapshots should be tested across an actual sensor or broker restart.",
        110: "Group review copy. Members should record their actual contributions and participation percentages in Table V and check the declaration against course rules."
    }
    for idx, value in texts.items():
        replace(p[idx], value)
    for idx in (42, 49, 53, 57):
        for run in p[idx].runs:
            run.font.name = "Times New Roman"
    picture(p[44], "architecture.png", 3.05)
    picture(p[63], "procedure.png", 3.05)
    for idx in (43, 62):
        p[idx].paragraph_format.keep_with_next = True
    simulated = [["Policy", "Requests", "Heartbeats", "Missed changes", "Max age (s)", "Over-target bay-seconds"]]
    measured = [["Policy", "Modified docs", "Replay (readings/s)", "Write p95 (ms)", "Server CPU (%)"]]
    for policy, label in zip(POLICIES, LABEL):
        r = center[policy]
        simulated.append([label] + [f"{int(r[k]):,}" for k in ("requests","heartbeats","missed_transitions","max_age_s","target_violations")])
        r = overlap[policy]
        measured.append([label, fmt(r, "modified_mean", 0), pm(r,"events_s",0), pm(r,"write_p95_ms",2), pm(r,"mongod_cpu_pct_one_core",1)])
    table_values(doc.tables[3], simulated)
    table_values(doc.tables[4], measured)
    capacity = [["Bays", "Readings/s", "Turnover/s", "Change-only reduction (%)", "Adaptive reduction (%)"]]
    for n in (100, 1000, 10000):
        selected = {r["policy"]: r for r in sim if (r["slots"],r["quiet"],r["probability"]) == (str(n),"60","0.01")}
        capacity.append([f"{n:,}", f"{n:,}", "1%", f"{float(selected['change']['reduction_pct']):.2f}", f"{float(selected['adaptive']['reduction_pct']):.2f}"])
    table_values(doc.tables[5], capacity)
    literature = doc.tables[2]
    replace(literature.rows[2].cells[3].paragraphs[0],
            "One collector at the top delivered 98.2% of packets. Delivery reliability leaves database confirmation age open.")
    replace(literature.rows[13].cells[3].paragraphs[0],
            "Shard count and query type changed relative performance. A serial current-state writer needs a separate test.")
    pic = p[70].insert_paragraph_before()
    picture(pic, "tradeoff.png", 6.6)
    pic.paragraph_format.keep_with_next = True
    cap = p[70].insert_paragraph_before("Fig. 3. (a) Confirmation-age violations for 1,000 simulated bays. (b) Mean replay rate ± one sample SD across three MongoDB trials. Circles denote 8 bays and squares 24 bays. Open markers denote 1% turnover and filled markers 10%. The vertical scale in (b) is logarithmic.")
    cap.runs[0].font.size = Pt(9)
    integrity = p[78].insert_paragraph_before(
        f"The server rejected malformed occupancy and a display-account write. Duplicate and late readings after suppression left the record unchanged. A fresh snapshot fenced pre-restart input, and an expired vacancy stayed unknown through an outage. An exact retry reconciled the previous write. Across the repeated live traces, {late:,} of {total:,} transition acknowledgements exceeded one second. Repetitions reuse the same input, so this fraction describes the measured runs only.")
    integrity.runs[0].font.name = "Times New Roman"
    comparison = p[80].insert_paragraph_before(
        f"Antonić et al. [9] measured energy savings in mobile sensing. Our gateway filters after sensor delivery, so its measured benefit is downstream. In the 100-bay replay, server CPU averaged {fmt(adaptive,'mongod_cpu_pct_one_core_mean')}% of one core under S3 and {fmt(periodic,'mongod_cpu_pct_one_core_mean')}% under S1. The corresponding mean replay times were {fmt(adaptive,'runtime_s_mean')} and {fmt(periodic,'runtime_s_mean')} seconds. Percentages describe activity during runs of different lengths. As in workload-sensitive database comparisons [13], [15], an operator should size for the remaining peaks and measure the intended hardware.")
    comparison.runs[0].font.name = "Times New Roman"
    doc.core_properties.title = p[9].text
    doc.core_properties.comments = ""
    output.parent.mkdir(exist_ok=True, parents=True)
    doc.save(output)
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("report/Smart Parking Research Report.docx"))
    parser.add_argument("--repository", default="")
    args = parser.parse_args()
    if args.output.resolve() == args.template.resolve():
        parser.error("Choose an output path separate from the original template.")
    build(args.template, args.output, args.repository)

