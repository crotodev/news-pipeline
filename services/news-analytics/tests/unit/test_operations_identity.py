"""Versioned opaque batch IDs preserve the complete composite identity."""
import base64
import json
import pytest
from app.queries.operations import encode_batch_id, decode_batch_id

def test_batch_identity_has_a_documented_stable_encoding_and_roundtrips():
    assert encode_batch_id("gen1",7)=="batch_v1_WyJnZW4xIiw3XQ"
    for generation in ("gen1","other-gen","a:b/c","unicode-\u00e9"):
        assert decode_batch_id(encode_batch_id(generation,7))==(generation,7)
    assert encode_batch_id("gen1",7)!=encode_batch_id("other-gen",7)

@pytest.mark.parametrize("value",["", "batch_v1_!", "batch_v1_"+"A"*2049, "batch_v1_WyJnZW4xIiw3XQ=", "legacy:gen1:7"])
def test_batch_identity_rejects_noncanonical_or_oversized_tokens(value):
    with pytest.raises(ValueError):decode_batch_id(value)

@pytest.mark.parametrize("pair",[["g",True],["g",1.0],["g",-1],["g",9223372036854775808],["",1],["g"*257,1],[{},1],["g",1,2]])
def test_batch_identity_rejects_invalid_coordinates(pair):
    token="batch_v1_"+base64.urlsafe_b64encode(json.dumps(pair,separators=(",",":")).encode()).rstrip(b"=").decode()
    with pytest.raises(ValueError):decode_batch_id(token)
