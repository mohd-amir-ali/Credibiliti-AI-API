"""Fit the v2 research model from the original UCI 350 CSV using Python 3.12."""
import argparse
import csv
import hashlib
import json
import math
import random
from collections import Counter
from pathlib import Path

SOURCE_SHA256 = "45bcf4df62ff2e237a74eb155cabfb4bbbc171219a0637daef44fdad07503dd0"
FEATURES = ["latest_delay", "previous_delay", "older_delayed_months"]


def train(source):
    if hashlib.sha256(source.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise ValueError("Expected the original UCI 350 data.csv; check the source checksum.")
    with source.open(newline="") as stream:
        rows = []
        for record in csv.DictReader(stream):
            months = [int(record[f"X{i}"]) for i in range(6, 12)]
            features = (min(3, max(0, months[0])), min(3, max(0, months[1])),
                        sum(delay > 0 for delay in months[2:]))
            rows.append((features, int(record["Y"])))
    random.Random(2026).shuffle(rows)
    training, testing = rows[:24000], rows[24000:]
    counts = Counter(training)
    means = [sum(x[j] for x, _ in training) / len(training) for j in range(3)]
    weights = [0.] * 4  # Intercept followed by the three slopes.

    def score(x):
        return 1 / (1 + math.exp(-sum(a*b for a, b in zip(weights, (1, *x)))))

    for _ in range(1200):
        grad = [0.] * 4
        for (x, y), count in counts.items():
            residual = count * (score(x) - y)
            for j, value in enumerate((1, *x)):
                grad[j] += residual * value
        for j in range(4):
            weights[j] -= 0.2 * grad[j] / len(training)
    predictions = [(score(x), y) for x, y in testing]
    # Tied scores receive half credit for positive-negative pairs.
    ranks = {}
    for probability, actual in predictions:
        ranks.setdefault(probability, [0, 0])[actual] += 1
    lower_negatives = concordant = 0
    for _, (neg, pos) in sorted(ranks.items()):
        concordant += pos * (lower_negatives + neg / 2)
        lower_negatives += neg
    positives = sum(y for _, y in predictions)
    prevalence = sum(y for _, y in training) / len(training)
    return {"id": "uci350-delay-logit-v1", "features": FEATURES, "intercept": weights[0],
            "weights": weights[1:], "training_means": means, "source_sha256": SOURCE_SHA256,
            "train_rows": len(training), "test_rows": len(testing), "test_positives": positives,
            "roc_auc": concordant / (positives * lower_negatives),
            "brier_score": sum((p-y)**2 for p, y in predictions) / len(testing),
            "constant_brier_score": sum((prevalence-y)**2 for _, y in predictions) / len(testing)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(train(args.csv), indent=2) + "\n")
