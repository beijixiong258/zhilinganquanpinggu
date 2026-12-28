"""Byte-for-byte shared prompt and assistant-only targets for MiniCPM5."""
from pathlib import Path

from . import protocol as io

MODEL = Path(__file__).resolve().parent / "model"
LIMIT = 32768
STOP = 130073


def tokenizer():
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(MODEL, local_files_only=True, trust_remote_code=False)
    assert tok.is_fast and tok.pad_token_id == 1 and tok.convert_tokens_to_ids("<|im_end|>") == STOP
    return tok


def data_tokens(tok, raw, offsets=False):
    opt = dict(add_special_tokens=False, return_offsets_mapping=offsets, return_attention_mask=False)
    result = tok(raw, **opt)
    if not set(result["input_ids"]).isdisjoint(set(tok.all_special_ids) | {130072, STOP}):
        result = tok(raw, split_special_tokens=True, **opt)
        if not set(result["input_ids"]).isdisjoint(set(tok.all_special_ids) | {130072, STOP}):
            raise ValueError("cannot safely encode control text")
    if tok.decode(result["input_ids"], skip_special_tokens=False,
                  clean_up_tokenization_spaces=False) != raw:
        raise ValueError("non_reversible_content")
    return result


def prefix(tok, messages):
    if [m["role"] for m in messages] != ["system", "user"]:
        raise ValueError("no answer or retry in requests")
    text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    assert text.endswith("<|im_start|>assistant\n<think>\n\n</think>\n\n")
    user = messages[1]["content"]
    left, sep, right = text.partition(user)
    assert sep and user not in right and right.startswith("<|im_end|>")
    # The untrusted data is never tokenized as a control sequence.
    payload = data_tokens(tok, user)["input_ids"]
    ids = tok.encode(left, add_special_tokens=False) + payload + tok.encode(right, add_special_tokens=False)
    if len(ids) + io.MAX_NEW_TOKENS > LIMIT:
        raise ValueError("context_too_long_no_truncation")
    return ids
