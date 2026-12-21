# Maestro Lead Audit

A connector times out after Salesforce saves a Lead. Before retrying, check whether the original LinkedIn Lead Gen Form response already has a Salesforce person ID. This offline Python tool matches CSV exports and points you to the rows that need review.

## Try the example

Use Python 3.9 or later. No dependencies or credentials are required.

```sh
python3 lead_audit.py examples/source.csv examples/salesforce.csv --attempts examples/attempts.csv
```

The example deliberately exits with code 1. Four attempts cover three responses and two distinct Salesforce records. Open the files to follow the two cases.

* Source row 2 has two attempts, rows 2 and 3, and one Salesforce receipt, row 2. Check which step timed out before you retry. Creating another Lead could introduce a duplicate.
* Source rows 3 and 4 are separate submissions by the same person. Both map to one Lead. Both responses still count.

The IDs are fictional. The [LinkedIn to Salesforce guide](https://maestrogtm.com/salesforce-linkedin-ads-integration/) explains how to check the person, Campaign Member and owner separately. See [the timeout example](https://maestrogtm.com/salesforce-linkedin-ads-integration/#orbit-ledger-a-retry-could-create-a-duplicate) for the retry decision.

## Use your exports

Choose one LinkedIn account, Salesforce org, reporting window and timezone. Separate test submissions from live ones. Use a single Salesforce ID format throughout. Keep the original text fields intact, including leading zeros. A spreadsheet can silently round long IDs.

| CSV | Default columns | Expected contents |
| --- | --- | --- |
| LinkedIn responses | `response_id` | One row per submitted form response |
| Salesforce receipts | `response_id,person_id` | The original response ID paired with the Salesforce Lead or Contact ID from a confirmed write or lookup |
| Connector attempts (optional) | `response_id` | One row per run, including timeouts and retries |

If Salesforce keeps only the latest response ID on each person, export the integration ledger so you can trace earlier submissions. A missing export row alone cannot prove delivery failed.

Use UTF-8 comma-separated files with a header. The following example maps custom column names. Replace the paths and column names with yours.

```sh
python3 lead_audit.py /private/responses.csv /private/receipts.csv \
  --source-id 'LinkedIn Response ID' --crm-id LinkedIn_Response_ID__c \
  --person-id Id --attempts /private/runs.csv --attempt-id ResponseKey
```

## Read the JSON report

Each group uses an exact response ID match. Case, punctuation and spaces matter. The output contains counts, issue codes and record numbers. The header is record 1. A quoted field spanning multiple lines still belongs to one record. Add `--all` to include groups with no flags.

| Flag | What to check |
| --- | --- |
| `multiple_attempts` | Check the first run and the latest Salesforce state. Resume only a confirmed missing step. |
| `repeated_source` | Look for overlap between source exports. The ID counts once. |
| `repeated_person_receipt` | Several rows record the same response and person pair. Check for repeated logs. |
| `multiple_people` | One response points to several person IDs. Pause retries and check Lead and Contact matching rules. |
| `no_salesforce_row` | Check pending runs and rejection logs before deciding whether to replay. |
| `outside_source` | An attempt or receipt has no matching source response. Check the export filters. |
| `missing_response_id`, `missing_person_id` | Repair the mapping. Empty fields, whitespace-only fields and the placeholder `Unknown` are missing. Each missing response ID gets its own row in the report. |
| `response_whitespace`, `person_whitespace` | The value has leading or trailing whitespace. Check the original export before changing it. |

Counts describe evidence in the files. A response with one distinct person ID can still have warnings. This tool cannot verify campaign membership, ownership or the success of the entire sync. It never calls a service or retries a write. Keep your exports outside the repository and handle the report privately.

Exit codes are 0 for no flags, 1 for review and 2 for a file, format or argument error. Run `python3 -B -m unittest -v` to test locally.

## Troubleshooting

Use [Lead Audit discussions](https://github.com/timkeeeeeen/maestro-lead-audit/discussions) for questions about row counts or connector retries. Share only fictional examples. Keep Salesforce exports, personal data and credentials private.
