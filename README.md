# Automotive process agents

A Databricks setup for a car maker: 12 fixed checks, two Genie Agents (warranty and supplier recovery, plant quality and engineering change), and proposals that a person signs. It comes with a simulator for the data and a catalogue of 108 planned agents.

## What is here

| Folder | What it holds |
|---|---|
| `databricks.yml`, `resources/` | The setup job and the checks job |
| `genie/` | The two Genie Agents, deployed after the setup job |
| `src/`, `sql/` | Loading, metric views, functions, tests on the data, sign-off and access |
| `docs/architecture.md`, `docs/data-contract.md` | How it fits together, and what each number means |
| `catalogue/` | 108 agent definitions with process codes, tools, tables and approval rules |
| `docs/use_cases.md` | 60 use cases with prompts, data sources and expected output |
| `docs/engineering_layer_prd.md` | Spec for the engineering data: parts, changes, failures and field complaints |
| `scripts/`, `data/generator/` | The data simulator |
| `sample/` | The first 20 rows of every table the simulator creates |

## Deploy it

You need the Databricks CLI signed in to your workspace, a Unity Catalog catalog you may create a schema in, and a SQL warehouse. Create the schema `automotive_agents` in that catalog first. Put your own profile, catalog and warehouse in place of the capitals.

```bash
databricks bundle deploy --profile PROFILE --var catalog=CATALOG
databricks bundle run setup --profile PROFILE --var catalog=CATALOG
databricks bundle run checks --profile PROFILE --var catalog=CATALOG
cd genie && databricks bundle deploy --profile PROFILE --var catalog=CATALOG,warehouse_id=WAREHOUSE_ID
```

Then read `check_results` and `open_proposals`, sign with `sql/decide.sql`, and set access with `sql/grants.sql`. To have a model word the summaries, add `--var model=system.ai.gpt-oss-20b` when you deploy.

**Not tried on a workspace yet.** The loading, the views and all 12 checks were run on open source Spark 4.0. Metric views, Genie Agents, `ai_query` and the deployment itself only exist on Databricks, so expect to fix small things on the first run.

## Create the data without Databricks

Needs Python 3.10 or later.

```bash
pip install -r requirements.txt
cd data && python3 ../scripts/generate_automotive_data.py && cd ..
python3 scripts/generate_engineering_layer.py
python3 -m pytest data/generator
```

Install `pyspark` and Java 17 or 21 as well, then run `python3 -m pytest tests` for the full setup test.

The simulator writes nine SQLite databases (about 18 MB) to `data/`. Run the first script from inside `data/`, because it deletes and recreates its databases in the folder it runs in.

## About the data

The company, customers, vehicles and suppliers are made up. The one real source is `data/nhtsa_odi_cache.json`: 404 public complaints from the US National Highway Traffic Safety Administration.

Process codes follow the APQC Process Classification Framework, version 7.2.2. Get the framework itself from APQC.

## Licence

Apache License 2.0, see `LICENSE`. It does not cover the complaints in `data/nhtsa_odi_cache.json`, which are US government records, or the APQC process codes and names, which belong to APQC.
