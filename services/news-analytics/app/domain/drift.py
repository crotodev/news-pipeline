"""Distribution drift, never accuracy. Fixed additive smoothing, base-2 JS."""
from math import isfinite, log2

MIN_SAMPLES = 30
SMOOTHING_ALPHA = 0.5
CONFIDENCE_EDGES = tuple(i / 10 for i in range(11))


def confidence_histogram(values):
    counts = [0] * 10
    for value in values:
        if type(value) in (int, float) and isfinite(value) and 0 <= value <= 1:
            counts[min(int(value * 10), 9)] += 1
    return counts


def compare_distributions(current, baseline, vocabulary, baseline_vocabulary):
    result = dict(state='unavailable', reason=None, divergence=None,
                  sample_counts=[sum(current),sum(baseline)], minimum_samples=MIN_SAMPLES,
                  smoothing_alpha=SMOOTHING_ALPHA, logarithm_base=2)
    if not vocabulary or vocabulary != baseline_vocabulary or len(current) != len(vocabulary) or len(baseline) != len(vocabulary):
        return {**result,'reason':'vocabulary_mismatch'}
    if any(type(n) is not int or n < 0 for n in [*current,*baseline]):
        raise ValueError('Counts must be nonnegative integers')
    if min(result['sample_counts']) < MIN_SAMPLES:
        return {**result,'reason':'insufficient_samples'}
    def smooth(counts):
        total=sum(counts)+SMOOTHING_ALPHA*len(counts)
        return [(n+SMOOTHING_ALPHA)/total for n in counts]
    p,q=smooth(current),smooth(baseline)
    m=[(a+b)/2 for a,b in zip(p,q)]
    divergence=sum(a*log2(a/c)+b*log2(b/c) for a,b,c in zip(p,q,m))/2
    return {**result,'state':'ok','divergence':max(0.0,divergence)}
