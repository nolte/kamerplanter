# Shared plant-data rules

The domain rules every agent and skill here uses to judge plant data. They are owned by
[`nolte/kamerplanter-goose`](https://github.com/nolte/kamerplanter-goose); agents cannot read
another repository at run time, so this directory holds a copy (#3457).

| File | Content | Canonical source in `kamerplanter-goose` |
|---|---|---|
| `source-rules.md` | Source hierarchy, number of sources, confidence levels, plausibility checks, lifecycle | `spec/process/species-baseline-verification/` |
| `pest-rules.md` | Pest biology tests, from identification to control | `spec/process/pest-pressure-assessment/` |
| `personas.md` | Persona profiles and their evidence discipline | `spec/process/grower-persona-review/` and the four `*-review` skills |
| `LICENSE` | MIT licence of the source | `LICENSE` |
| `vendor.json` | Source repository, commit, copied headings, checksums | (local) |

## Reading the copy from here

- The texts were written for Goose recipes that read a Kamerplanter instance through MCP. The
  **rules** apply here unchanged. Tool names (`get_pest`, `get_sowing_calendar`, …), measured
  field gaps and the sentence "You review this repository's recipes" do not: each agent and
  skill here states its own review target, paths, report format and severity scale.
- Do not restate a rule from these files in an agent or skill. Name the file instead.

## Changing or updating

Never edit the vendored files: the pre-commit hook `plant-data-rules` compares checksums and
also runs in the required `static` CI job. Change the rule in `kamerplanter-goose` first.
Updating the copy is a manual step, there is no automatic pull request:

```bash
git -C <kamerplanter-goose checkout> fetch origin
task plant-data-rules:update -- <kamerplanter-goose checkout> --ref origin/develop
```

The check does not notice that a newer version exists. To copy another section, add its heading
to `vendor.json` and run the same command.
