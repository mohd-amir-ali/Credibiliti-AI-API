"""Fit the US mortgage research model from three local Freddie Mac annual sample ZIPs."""
import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
from itertools import groupby
import math
from pathlib import Path
from zipfile import ZipFile

FEATURES = ["orig_credit_score", "dti_pct", "ltv_pct"]
MONTHS = 24
REPORTING_THRESHOLD = 0.5


def month_number(value):
    year, month = int(value[:4]), int(value[4:])
    if len(value) != 6 or not 1 <= month <= 12:
        raise ValueError("Invalid reporting month")
    return 12 * year + month - 1


@dataclass
class Loan:
    first_month: int
    features: tuple
    observed: int = 0
    event_month: int = MONTHS
    payoff_month: int = MONTHS

    def update(self, month, status, zero_balance):
        offset = month - self.first_month
        if not 0 <= offset < MONTHS:
            return
        if status.isdigit() and 0 <= int(status) <= 99:
            self.observed |= 1 << offset
            if int(status) >= 3:
                self.event_month = min(offset, self.event_month)
        if zero_balance == b"01":
            self.payoff_month = min(offset, self.payoff_month)

    def outcome(self):
        last = min(self.event_month, self.payoff_month, MONTHS - 1)
        required = (1 << (last + 1)) - 1
        if self.observed & required != required:
            return None
        return int(self.event_month <= last)


def read_vintage(directory, year):
    path = directory / f"sample_{year}.zip"
    loans = {}
    counts = Counter()
    with ZipFile(path) as archive:
        with archive.open(f"sample_orig_{year}.txt") as stream:
            for line in stream:
                fields = line.rstrip(b"\r\n").split(b"|")
                if len(fields) != 31:
                    raise ValueError("Unexpected origination schema")
                counts["originations"] += 1
                raw = [fields[i] for i in (0, 9, 11)]
                if all(v.isdigit() for v in raw):
                    score, dti, ltv = map(int, raw)
                    if 300 <= score <= 850 and 0 <= dti <= 65 and 6 <= ltv <= 105:
                        key = fields[19]
                        if key in loans:
                            raise ValueError("Duplicate origination identifier")
                        loans[key] = Loan(month_number(fields[1]), (score, dti, ltv))
                        continue
                counts["excluded_features"] += 1
        with archive.open(f"sample_perf_{year}.txt") as stream:
            for line in stream:
                fields = line.split(b"|", 9)
                loan = loans.get(fields[0])
                if loan is not None:
                    loan.update(month_number(fields[1]), fields[3], fields[8])
    rows = []
    for loan in loans.values():
        outcome = loan.outcome()
        if outcome is None:
            counts["excluded_followup"] += 1
        else:
            rows.append((*loan.features, outcome))
            counts["events"] += outcome
    if not rows:
        raise ValueError("No eligible loans")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return rows, {**counts, "included": len(rows), "archive_sha256": digest}


def solve(matrix, vector):
    """Small dense Newton system using elimination with partial pivoting."""
    rows = [a[:] + [b] for a, b in zip(matrix, vector)]
    size = len(rows)
    for i in range(size):
        j = max(range(i, size), key=lambda k: abs(rows[k][i]))
        rows[i], rows[j] = rows[j], rows[i]
        pivot = rows[i][i]
        if abs(pivot) < 1e-12:
            raise ValueError("Singular training design")
        rows[i] = [v / pivot for v in rows[i]]
        for j in range(size):
            if j != i:
                scale = rows[j][i]
                rows[j] = [v - scale * p for v, p in zip(rows[j], rows[i])]
    return [row[-1] for row in rows]


def fit(rows):
    means = [sum(row[i] for row in rows) / len(rows) for i in range(3)]
    sd = [math.sqrt(sum((row[i] - m)**2 for row in rows) / len(rows)) for i, m in enumerate(means)]
    groups = Counter(rows)
    design = [([1., *((row[i] - means[i]) / sd[i] for i in range(3))], row[3], n)
              for row, n in groups.items()]
    rate = sum(row[3] for row in rows) / len(rows)
    beta = [math.log(rate / (1 - rate)), 0., 0., 0.]
    for _ in range(30):
        grad = [0.] * 4
        hessian = [[0.] * 4 for _ in beta]
        for x, label, n in design:
            p = 1 / (1 + math.exp(-sum(a*b for a, b in zip(beta, x))))
            error, variance = n * (label - p), n * p * (1 - p)
            for i in range(4):
                grad[i] += error * x[i]
                for j in range(i+1):
                    hessian[i][j] += variance * x[i] * x[j]
        for i in range(4):
            for j in range(i):
                hessian[j][i] = hessian[i][j]
        step = solve(hessian, grad)
        beta = [a+b for a, b in zip(beta, step)]
        if max(map(abs, step)) < 1e-9:
            break
    else:
        raise ValueError("Model failed to converge")
    weights = [b/s for b, s in zip(beta[1:], sd)]
    intercept = beta[0] - sum(w*m for w, m in zip(weights, means))
    return intercept, weights, means, rate


def evaluate(rows, intercept, weights, rate):
    scores = sorted((1 / (1 + math.exp(-(intercept + sum(w*x for w, x in zip(weights, row))))), row[3])
                    for row in rows)
    lower_negatives = 0
    wins = 0.
    for _, group in groupby(scores, key=lambda item: item[0]):
        labels = [y for _, y in group]
        positives = sum(labels)
        negatives = len(labels) - positives
        wins += positives * (lower_negatives + negatives / 2)
        lower_negatives += negatives
    n = len(scores)
    events = sum(y for _, y in scores)
    predicted_events = sum(p >= REPORTING_THRESHOLD for p, _ in scores)
    true_positives = sum(p >= REPORTING_THRESHOLD and y == 1 for p, y in scores)
    false_positives = predicted_events - true_positives
    true_negatives = n - events - false_positives
    classification = {
        "threshold": REPORTING_THRESHOLD, "rows": n, "events": events,
        "true_positives": true_positives, "false_positives": false_positives,
        "true_negatives": true_negatives, "false_negatives": events - true_positives,
        "accuracy": (true_negatives + true_positives) / n,
        "no_event_accuracy": (n - events) / n, "recall": true_positives / events,
    }

    def calibration(group):
        return {"rows": len(group), "observed": sum(y for _, y in group)/len(group),
                "predicted": sum(p for p, _ in group)/len(group)}
    return {"classification": classification, "roc_auc": wins / (events * (n-events)),
            "brier_score": sum((p-y)**2 for p, y in scores)/n,
            "baseline_brier": sum((rate-y)**2 for _, y in scores)/n,
            "calibration": calibration(scores),
            "risk_quintiles": [calibration(scores[i*n//5:(i+1)*n//5]) for i in range(5)]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample_directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    train = []
    vintages = {}
    for year in (2018, 2019):
        rows, vintages[year] = read_vintage(args.sample_directory, year)
        train.extend(rows)
    intercept, weights, means, rate = fit(train)
    test, vintages[2022] = read_vintage(args.sample_directory, 2022)
    training_report = evaluate(train, intercept, weights, rate)
    model = {"training_evaluation": {k: training_report[k] for k in
                                     ("classification", "roc_auc", "brier_score", "calibration")},
             "id": "freddie-mac-sflld-24m-logit-v1", "features": FEATURES,
             "target": "90_plus_days_delinquent_first_24_payment_months",
             "intercept": intercept, "weights": weights, "training_means": means,
             "training_event_rate": rate, "train_rows": len(train), "test_rows": len(test),
             "vintages": vintages, **evaluate(test, intercept, weights, rate)}
    args.output.write_text(json.dumps(model, indent=2) + "\n")


if __name__ == "__main__":
    main()
