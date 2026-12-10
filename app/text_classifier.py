"""Small, request-scoped multinomial naive Bayes text classifier.

This module is not a language model and does not contact a model provider or
persist examples. Its caller is responsible for authorization and data rights.
"""
from collections import Counter, defaultdict
from math import exp, log
import re

TOKEN = re.compile(r"[^\W_]+", re.UNICODE)


def _tokens(text):
    return TOKEN.findall(text.casefold())


def classify(examples, queries):
    """Fit from labelled examples and classify queries; unknown text abstains."""
    document_counts = Counter()
    token_counts = defaultdict(Counter)
    vocabulary = set()
    for example in examples:
        label, text = example["label"], example["text"]
        words = _tokens(text)
        if not words:
            raise ValueError("Each training example must contain a word or number")
        document_counts[label] += 1
        token_counts[label].update(words)
        vocabulary.update(words)
    if not 2 <= len(document_counts) <= 10 or min(document_counts.values()) < 2:
        raise ValueError("Provide 2–10 labels with at least two examples per label")

    labels = sorted(document_counts)
    vocabulary_size = len(vocabulary)
    token_totals = {label: sum(token_counts[label].values()) for label in labels}
    results = []
    for query in queries:
        known = [word for word in _tokens(query) if word in vocabulary]
        if not known:
            results.append({"label": None, "scores": {}, "reason": "no_known_terms"})
            continue
        # Laplace-smoothed multinomial log likelihood and empirical class prior.
        weights = {
            label: log(document_counts[label] / len(examples)) + sum(
                log((token_counts[label][word] + 1) / (token_totals[label] + vocabulary_size))
                for word in known
            ) for label in labels
        }
        maximum = max(weights.values())
        exponentials = {label: exp(weights[label] - maximum) for label in labels}
        total = sum(exponentials.values())
        results.append({"label": max(labels, key=lambda label: weights[label]),
                        "scores": {label: exponentials[label] / total for label in labels},
                        "reason": "classified"})
    return {"algorithm": "multinomial_naive_bayes_laplace_v1",
            "example_count": len(examples), "label_count": len(labels),
            "vocabulary_size": vocabulary_size, "predictions": results}
