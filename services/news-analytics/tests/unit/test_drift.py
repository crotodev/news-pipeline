import pytest
from app.domain.drift import compare_distributions, confidence_histogram


def test_identical_zero_and_smoothing_handles_disjoint_counts():
    a = compare_distributions([30, 0], [30, 0], ['Company','Artist'], ['Company','Artist'])
    assert a['state'] == 'ok' and a['divergence'] == 0
    b = compare_distributions([30,0],[0,30],['Company','Artist'],['Company','Artist'])
    assert 0 < b['divergence'] < 1 and b['smoothing_alpha'] == .5
    assert b['sample_counts'] == [30,30]


def test_minimum_samples_and_vocabulary_refuse_invalid_comparison():
    assert compare_distributions([29,0],[30,0],['A','B'],['A','B'])['reason'] == 'insufficient_samples'
    assert compare_distributions([30,0],[30,0],['A','B'],['A','C'])['reason'] == 'vocabulary_mismatch'
    assert compare_distributions([30,0],[30,0],['A','B'],['B','A'])['reason'] == 'vocabulary_mismatch'


def test_fixed_confidence_bins_include_one_and_reject_nonfinite():
    assert confidence_histogram([0,.1,.999,1,None,float('nan'),-1,2]) == [1,1,0,0,0,0,0,0,0,2]
