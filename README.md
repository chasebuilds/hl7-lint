# hl7-lint

[![ci](https://github.com/chasebuilds/hl7-lint/actions/workflows/ci.yml/badge.svg)](https://github.com/chasebuilds/hl7-lint/actions) ![python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue) ![license MIT](https://img.shields.io/badge/license-MIT-green)

A parser, validator and flattener for HL7 v2-style messages. Point it at an `.hl7` file, an MLLP
capture or a folder of them and it reads the delimiters from MSH, resolves escape sequences,
splits batches (FHS, BHS, BTS, FTS), strips MLLP framing, and checks each message against a
small message-structure profile you can edit (segment order, required and repeating segments,
required fields, date and time formats, field lengths, allowed result statuses and abnormal
flags). Seventeen rules, `HL001` to `HL017`, say what is wrong and where. It also flattens
messages into tidy CSV tables (patients, visits, events, observations with value, units,
reference range and abnormal flag), writes a JSON dump, generates an ACK (AA, AE or AR) for every
message, and renders a self-contained HTML report with a viewer that highlights the bad field.

**Who it's for:** interface analysts, integration engineers and data teams who receive HL7 v2
feeds and want to see what is wrong with a file before it reaches an engine, and who want the
same messages as tables for a first look at the data.

**All data in this repository is synthetic.** The demo files come from a seeded generator in the
repo. They describe no real patient, facility or encounter, and no protected health information
(PHI) is used, stored or needed. Names such as "TESTPATIENT^ALPHA", medical record numbers such
as "TM100231", the facility "TESTHOSP" and every result value are invented. Do not put real
messages into the demo folders, an issue or a pull request.

**Scope.** This is built from general knowledge of the HL7 v2 structure, not from the standard's
text. It is not a certified or conformance-tested implementation, and it does not replace the
validation in your interface engine or the specification itself. The built-in profile is a small
flat approximation of eight message types (ADT A01, A02, A03, A04, A08, A11, A13 and ORU R01),
meant to be edited for your own feed.

![Overview of the hl7-lint report, light theme](docs/overview-light.png)

![Message viewer with the flagged field highlighted, dark theme](docs/viewer-dark.png)

[Live example report](https://chasebuilds.github.io/hl7-lint/example-report.html) (the committed demo, rendered from synthetic data).

## What it answers

Numbers below are from the committed synthetic demo (3 files, 5 batches, 198 messages).

- How clean is a feed? 198 messages in 3 files (one of them MLLP-framed) hold 1,318 segments; 147 messages are clean and 51 carry at least one finding. There are 54 findings (42 error, 12 warning): 51 sit inside messages and 3 on batch or file trailers, which belong to no message. Every rule fires exactly the number of times the generator planted it.
- Which messages would a receiver reject? The ACKs say 159 accept (AA), 34 application error (AE) and 5 reject (AR). The 5 rejects are the 3 with unusable MSH or delimiters and the 2 with a message type outside the profile.
- Do the batch envelopes add up? Not in the demo's admissions file: two batches say 46 and 42 messages but hold 45 and 43, and the file trailer says 4 batches for 3.
- Who is in the data, and what happened to them? The messages flatten to 50 patients and 48 visits across 195 events (31 A01, 16 A04 and 30 A03 among them); 3 A08 updates arrive for patients who were never admitted in the file.
- What do the results look like? 396 observations, 343 of them numeric; senders flagged 148 numeric results low or high, and creatinine is flagged most often (24 results).

- Stdlib only at runtime (Python 3.11+). No dependencies.
- Outputs: text, JSON, CSV, ACK messages, and a self-contained HTML report with inline SVG charts and tabs, light and dark themes (no CDN, no external assets, no chart library).
- Rules are labelled `HL001` to `HL017` so a finding can be cited, filtered and tracked.
- Everything is deterministic: the data generator is seeded and every check is plain code.
- Related: [bed-census](https://github.com/chasebuilds/bed-census), an inpatient census analyzer,
  [ed-flow](https://github.com/chasebuilds/ed-flow), an ED throughput analyzer, and
  [denial-lab](https://github.com/chasebuilds/denial-lab), a claim denial analyzer, all built the
  same way.

## Quickstart

```text
pip install -e ".[dev]"
hl7-lint demo examples/demo
hl7-lint validate examples/demo
hl7-lint validate examples/demo --rule HL011
hl7-lint report examples/demo --format html -o report.html
hl7-lint flatten examples/demo --table observations
hl7-lint flatten examples/demo --json
hl7-lint ack examples/demo/results.hl7
hl7-lint parse examples/demo/framed.mllp
hl7-lint rules
hl7-lint profile
```

`validate` prints the findings as CSV and exits 1 if any is an error (0 for warnings only, 2 for
a problem with the input or profile). `--profile FILE` swaps the built-in profile for your own.

## Input

A path to one `.hl7` or `.mllp` file, or a folder (every `.hl7` and `.mllp` in it, by name).

- Segment terminators may be CR, LF or CRLF, mixed in one file; blank lines are ignored.
- MLLP framing (0x0B, the message, 0x1C, 0x0D) is stripped; several frames in one capture are read as several messages. Bytes between frames are ignored.
- The five delimiters (field, component, repetition, escape, subcomponent) are read from each MSH, so each message may use its own. FHS and BHS carry their own. A fifth encoding character (the v2.7 truncation character) is accepted, and `\P\` resolves to it.
- `""` is the explicit null. It is not a format error in a date/time field, an OBX value, status or flag; it does count as present for a required field. A field that holds only delimiters (`^^`) counts as empty.
- A file may be bare messages, or FHS / BHS / BTS / FTS batches, or both.
- Segments that appear before any MSH form a message without an MSH, which is reported as `HL001`.
- Bytes are read as UTF-8 (a BOM is accepted), falling back to Latin-1.

Escape sequences resolved when a value is read: `\F\` field, `\S\` component, `\T\`
subcomponent, `\R\` repetition, `\E\` escape, `\X..\` hex bytes, `\.br\` line break;
highlighting sequences (`\H\`, `\N\`) and local `\Z...\` sequences resolve to nothing. A sequence
that does not parse is kept as written and is what `HL014` looks for.

## Profile file

`hl7-lint profile` prints the built-in profile. Edit it and pass it with `--profile`. Structure
tokens: `NAME` optional, `NAME!` required, `NAME*` repeating, `NAME!*` both. Segments listed in
`group_starts` may begin a repeating group, so the order check restarts there.

```toml
# hl7-lint profile. Edit and pass it with --profile.
# Structure tokens: NAME optional, NAME! required, NAME* repeating, NAME!* both.
# group_starts lists segments that may begin a repeating group (they restart the order).
name = "default"

[message."ADT^A01"]
structure = [
    "MSH!", "SFT*", "EVN!", "PID!", "PD1", "NK1*", "PV1!", "PV2", "OBX*", "AL1*", "DG1*",
    "IN1*",
]

[message."ADT^A02"]
structure = ["MSH!", "SFT*", "EVN!", "PID!", "PD1", "PV1!", "PV2", "OBX*"]

[message."ADT^A03"]
structure = ["MSH!", "SFT*", "EVN!", "PID!", "PD1", "PV1!", "PV2", "OBX*", "DG1*", "PR1*"]

[message."ADT^A04"]
structure = [
    "MSH!", "SFT*", "EVN!", "PID!", "PD1", "NK1*", "PV1!", "PV2", "OBX*", "AL1*", "DG1*",
    "IN1*",
]

[message."ADT^A08"]
structure = [
    "MSH!", "SFT*", "EVN!", "PID!", "PD1", "NK1*", "PV1!", "PV2", "OBX*", "AL1*", "DG1*",
    "IN1*",
]

[message."ADT^A11"]
structure = ["MSH!", "SFT*", "EVN!", "PID!", "PD1", "PV1!", "PV2"]

[message."ADT^A13"]
structure = ["MSH!", "SFT*", "EVN!", "PID!", "PD1", "NK1*", "PV1!", "PV2", "OBX*", "DG1*"]

[message."ORU^R01"]
structure = ["MSH!", "SFT*", "PID!", "PD1", "PV1", "ORC", "OBR!*", "NTE*", "OBX*", "NTE*"]
group_starts = ["ORC", "OBR", "OBX"]

[fields]
required = [
    "MSH-10", "MSH-12", "PID-3", "PID-5", "PV1-2", "OBR-4", "OBX-2", "OBX-3", "OBX-11",
]
datetime = [
    "MSH-7", "EVN-2", "EVN-6", "PID-7", "PV1-44", "PV1-45", "OBR-7", "OBR-22", "OBX-14",
]

[max_length]
"PID-3" = 30
"PID-5" = 48
"PID-11" = 60
"PV1-3" = 40
"OBX-6" = 20
"OBX-7" = 30

[values]
types = ["CE", "CWE", "DT", "DTM", "FT", "ID", "IS", "NM", "SN", "ST", "TM", "TS", "TX"]
result_status = ["C", "D", "F", "I", "O", "P", "R", "S", "U", "W", "X"]
abnormal_flags = [
    "<", ">", "A", "AA", "B", "D", "H", "HH", "I", "L", "LL", "MS", "N", "R", "S", "U", "VS",
    "W",
]
```

## Rules

| Rule | Severity | What it means |
| --- | --- | --- |
| HL001 | error | MSH missing or delimiters unusable |
| HL002 | error | Unknown or unsupported message type |
| HL003 | error | Required segment missing |
| HL004 | error | Segment out of order |
| HL005 | warning | Unexpected segment for this message type |
| HL006 | error | Required field empty |
| HL007 | error | Date/time format wrong |
| HL008 | error | Date/time value invalid |
| HL009 | error | Duplicate message control id in the file |
| HL010 | error | Batch or file trailer count does not match |
| HL011 | error | OBX value does not fit its value type |
| HL012 | error | OBX-11 result status not allowed |
| HL013 | error | OBX-8 abnormal flag not allowed |
| HL014 | warning | Unescaped delimiter or broken escape suspected |
| HL015 | warning | A08 update for a patient never admitted in the file |
| HL016 | warning | Field longer than the profile maximum |
| HL017 | error | Segment repeated where the structure allows one |

Errors make `validate` exit 1 and turn the message's ACK into AE (AR for `HL001` and `HL002`).
Warnings never change the ACK. Each finding carries the file, message number, control id, rule,
segment and field, so the viewer can highlight it.

## Hand-worked examples

- An escaped value: `Smith\F\Jones \T\ Co` reads as `Smith|Jones & Co`, and writing that text
  back gives the same escaped form.
- A date that is the wrong shape and one that is the wrong value: `2026-02-30` is `HL007` (not a
  date/time), `20260230` is `HL008` (February 2026 has 28 days).
- Order: a message with PID before EVN is one `HL004` finding on EVN, not a missing segment.
- A batch trailer `BTS|3` over a batch of 2 messages is `HL010`; the ACK for the messages stays AA
  because the problem is in the envelope. A `BTS` with no `BHS` before it is also `HL010`, and it
  still counts as a segment.
- A numeric result `OBX|1|NM|NA^Sodium^TESTLAB||HIGH|...` is `HL011`, because `HIGH` is not a
  number; as an `ST` it would pass.

## Sample output

<!-- sample-start -->
```text
hl7-lint 0.1.0 report
3 files, 5 batches, 198 messages, 1,318 segments
50 patients, 48 visits, 396 observations
54 issues (42 error, 12 warning): 51 in 51 messages, 3 on batch or file envelopes; 147 messages clean
ACKs: 159 AA, 34 AE, 5 AR
message types: (no MSH) 1, (unusable delimiters) 2, ADT^A01 31, ADT^A02 11, ADT^A03 30, ADT^A04 16, ADT^A08 37, ADT^A11 6, ADT^A13 6, ADT^A99 1, ORM^O01 1, ORU^R01 56

rule  sev      count  title
HL001  error        3  MSH missing or delimiters unusable
HL002  error        2  Unknown or unsupported message type
```
<!-- sample-end -->

## Development

```text
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m pytest
.venv/Scripts/python -m ruff check .
```

The suite has 1,200 tests: parser edge cases (delimiters, terminators, escapes, MLLP, batches),
encode and decode round trips for every demo message, every rule with passing and failing
inputs, the profile loader, flattening, ACKs, the CLI, byte-for-byte checks of every file in
`examples/`, the HTML report, and repository hygiene. `python -m hl7_lint demo examples/demo`
regenerates the examples; a test fails if they drift.

## Honest limits

- A flat approximation: real v2 messages use nested groups, and this profile only models a
  repeating group restart for ORU. Check your own structures before trusting `HL003` to `HL005`.
- Only the data types the rules name are checked (NM, SN, DT, TM, DTM and TS values, and text types for stray delimiters). Table values for other fields are not validated.
- It reads messages; it does not send, route or store them, and there is no network code.
- A message whose delimiters are unusable is reported as `HL001` and not read further, so it is left out of the tables.
- `HL015` only looks inside one file. An A08 for a patient admitted in an earlier file is flagged.
- Version-specific details (v2.3 against v2.8) are not modelled; MSH-12 is only required to be present.
- The demo is cleaner than a real feed: the generator plants one defect per flagged message, so the 51 flagged messages carry exactly 51 in-message findings. Real files usually stack several findings on one bad message.

## License

MIT. See `LICENSE`.
