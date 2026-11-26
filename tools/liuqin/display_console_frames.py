#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Nonce-bound, checksummed console records; never reconstruct interrupted data."""
import base64
import binascii
import hashlib
import re

CHUNK_BYTES = 512
EMIT_BYTES = 8192
MAX_PAYLOAD_BYTES = 1024 * 1024
MAX_CHUNKS = (4 * ((MAX_PAYLOAD_BYTES + 2) // 3) + CHUNK_BYTES - 1) // CHUNK_BYTES
RS, US = b"\x1e", b"\x1f"
UUID = re.compile(rb"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def validate_names(nonce, name):
    if not re.fullmatch(r"[0-9a-f]{32}", nonce) or not re.fullmatch(r"[a-z][a-z0-9_]{0,40}", name):
        raise ValueError("invalid fixed frame identity")


def command(nonce, name, query):
    """Capture a fixed read-only command to RAM variables, then print small records.

    This creates no target file. The payload checksum and base64 are computed
    on the device; the actual record never occurs in the echoed command string.
    """
    validate_names(nonce, name)
    if "\n" in query or "\r" in query or not query:
        raise ValueError("one-line fixed query required")
    error = "printf '\\036LQE1|%s|%s|%s|%s\\037\\n' \"$_lq_nonce\" \"$_lq_name\""
    body = (
        f"_lq_nonce='{nonce}'; _lq_name='{name}'; "
        "LC_ALL=C; export LC_ALL; "
        f"set -o pipefail || {{ {error} pipeline 1; exit; }}; "
        "_lq_emit() { _lq_emit_pos=0; "
        "while [ \"$_lq_emit_pos\" -lt \"${#_lq_source}\" ]; do "
        f"printf '%s' \"${{_lq_source:_lq_emit_pos:{EMIT_BYTES}}}\" || return $?; "
        f"_lq_emit_pos=$(( _lq_emit_pos + {EMIT_BYTES} )); done; }}; "
        "_lq_boot=$(cat /proc/sys/kernel/random/boot_id); _lq_err=$?; "
        f"if [ \"$_lq_err\" -ne 0 ]; then {error} boot \"$_lq_err\"; exit; fi; "
        f"_lq_payload=$( ( {query} ) 2>&1 ); _lq_rc=$?; "
        f"if [ \"${{#_lq_payload}}\" -gt {MAX_PAYLOAD_BYTES} ]; then {error} limit 1; exit; fi; "
        "_lq_source=$_lq_payload; _lq_sum=$(_lq_emit | sha256sum); _lq_err=$?; "
        f"if [ \"$_lq_err\" -ne 0 ]; then {error} checksum \"$_lq_err\"; exit; fi; "
        "_lq_sum=${_lq_sum%% *}; "
        "_lq_encoded=$(_lq_emit | base64); _lq_err=$?; "
        f"if [ \"$_lq_err\" -ne 0 ]; then {error} encoding \"$_lq_err\"; exit; fi; "
        "_lq_source=$_lq_encoded; _lq_encoded=$(_lq_emit | tr -d '\\r\\n'); _lq_err=$?; "
        f"if [ \"$_lq_err\" -ne 0 ]; then {error} encoding \"$_lq_err\"; exit; fi; "
        f"_lq_total=$(( (${{#_lq_encoded}} + {CHUNK_BYTES - 1}) / {CHUNK_BYTES} )); "
        "if [ \"$_lq_total\" -eq 0 ]; then _lq_total=1; fi; _lq_seq=0; "
        "while [ \"$_lq_seq\" -lt \"$_lq_total\" ]; do "
        f"_lq_offset=$(( _lq_seq * {CHUNK_BYTES} )); _lq_piece=${{_lq_encoded:_lq_offset:{CHUNK_BYTES}}}; "
        "printf '\\036LQF1|%s|%s|%s|%s|%s|%s|%s|%s\\037\\n' "
        "\"$_lq_nonce\" \"$_lq_name\" \"$_lq_boot\" \"$_lq_seq\" \"$_lq_total\" "
        "\"$_lq_rc\" \"$_lq_sum\" \"$_lq_piece\" || exit $?; _lq_seq=$(( _lq_seq + 1 )); done"
    )
    return ("( " + body + " )\n").encode("ascii")


def _integer(value, maximum):
    if not re.fullmatch(rb"0|[1-9][0-9]{0,5}", value):
        raise ValueError("noncanonical frame integer")
    number = int(value)
    if number > maximum:
        raise ValueError("frame integer outside bounds")
    return number


def decode(data, nonce, name, expected_boot_id=None):
    """Accept only complete untouched frames with exact sequence and digest.

    Kernel noise outside records is ignored. Noise *inside* a record is never
    deleted or guessed: it yields an error or an incomplete result/deadline.
    """
    validate_names(nonce, name)
    key = nonce.encode() + b"|" + name.encode() + b"|"
    prefix = RS + b"LQF1|" + key
    error_prefix = RS + b"LQE1|" + key
    error_start = data.find(error_prefix)
    if error_start >= 0:
        error_end = data.find(US, error_start)
        if error_end >= 0:
            fields = data[error_start + 1:error_end].split(b"|")
            if len(fields) != 5 or fields[3] not in (b"pipeline", b"boot", b"limit", b"checksum", b"encoding"):
                raise ValueError("malformed transport-error record")
            code = _integer(fields[4], 255)
            raise ValueError(f"device framing operation {fields[3].decode()} failed: {code}")
    offset, pieces, identity = 0, [], None
    while True:
        start = data.find(prefix, offset)
        if start < 0:
            break
        end = data.find(US, start)
        if end < 0:
            if len(data) - start > 1024:
                raise ValueError("interrupted/oversized console frame")
            return None
        if end - start > 1024:
            raise ValueError("console frame exceeds bound")
        fields = data[start + 1:end].split(b"|")
        if len(fields) != 9 or fields[:3] != [b"LQF1", nonce.encode(), name.encode()]:
            raise ValueError("corrupt console frame")
        boot, sequence, count, status, checksum, piece = fields[3:]
        if not UUID.fullmatch(boot) or not re.fullmatch(rb"[0-9a-f]{64}", checksum):
            raise ValueError("invalid boot identity/checksum in console frame")
        if expected_boot_id is not None and boot.decode() != expected_boot_id:
            raise ValueError("boot changed after fresh identity guard")
        sequence, count, status = _integer(sequence, MAX_CHUNKS - 1), _integer(count, MAX_CHUNKS), _integer(status, 255)
        if count == 0 or sequence != len(pieces) or sequence >= count:
            raise ValueError("missing/duplicate/out-of-order console frame")
        current = (boot, count, status, checksum)
        if identity is not None and identity != current:
            raise ValueError("console frame identity/status/checksum changed")
        identity = current
        if len(piece) > CHUNK_BYTES or not re.fullmatch(rb"[A-Za-z0-9+/]*={0,2}", piece):
            raise ValueError("interrupted or invalid base64 console payload")
        if sequence < count - 1 and (len(piece) != CHUNK_BYTES or b"=" in piece):
            raise ValueError("short nonfinal console payload")
        pieces.append(piece)
        offset = end + 1
    if identity is None or len(pieces) < identity[1]:
        return None
    try:
        payload = base64.b64decode(b"".join(pieces), validate=True)
    except binascii.Error as exc:
        raise ValueError("invalid encoded console payload") from exc
    if len(payload) > MAX_PAYLOAD_BYTES or base64.b64encode(payload) != b"".join(pieces):
        raise ValueError("noncanonical or oversized console payload")
    if hashlib.sha256(payload).hexdigest().encode() != identity[3]:
        raise ValueError("console payload checksum mismatch; do not reconstruct")
    return {"boot_id": identity[0].decode(), "returncode": identity[2], "sha256": identity[3].decode(),
            "frame_count": len(pieces), "bytes": len(payload), "payload": payload}
