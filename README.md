# Bundesdaten Desk (`mcp-germany`)

![Status: alpha](https://img.shields.io/badge/status-alpha-205782)

One read-only MCP server for German public data, with source attribution and explicit access requirements.

![Transcript from a real MCP client session listing and calling tools](docs/demo.png)

## The problem

A timetable subscription, a weather observation and a public website are not interchangeable APIs. The server exposes narrowly scoped tools and tells clients whether they received data or just a link.

## Features, credentials and terms

Provider review: **2026-12-13**. The Apache license covers code, not third-party data. The server uses fixed providers, bounded responses, timeouts, per-process per-host throttling, and no automatic retries.

| Tool | Access and output |
|---|---|
| `holidays` | Public and school holidays for all 16 Bundesländer. [OpenHolidays API](https://www.openholidaysapi.org/en/), no key; [ODbL](https://www.openholidaysapi.org/de/faq/). Two recorded responses in `tests/fixtures` are from its DE-BW query for 2025-01-01, not Apache-licensed synthetic data. |
| `observation`, `warnings` | No key. [DWD Open Data](https://opendata.dwd.de/weather/) station POI observations and DWD WarnWetter headlines, with timestamps. [DWD attribution / CC BY 4.0](https://www.dwd.de/DE/service/rechtliche_hinweise/rechtliche_hinweise.html). Not for emergency alerting. |
| `station_board` | Current [DB OpenBoards](https://developers.deutschebahn.com/db-api-marketplace/apis/product/open-boards) arrivals or departures by EVA station and timezone-aware start. Use your own subscribed `DB_CLIENT_ID` and `DB_API_KEY`; planned and predicted information is returned as supplied by DB. See the [request documentation](https://developer-docs.deutschebahn.com/doku/apis/open_boards.html) and the product's terms. |
| `timetable` | Legacy planned movements for **existing** Timetables subscribers only. DB no longer accepts new subscriptions; see its [migration notice](https://www.dbinfrago.com/web/aktuelles/kund-inneninformationen/kund-inneninformationen/2026-kw47-einfuehrung-openboards-api-14054322). Use `station_board` for new integrations. Attribute Deutsche Bahn; the legacy output is not a real-time delay forecast. |
| `connections` | Journey options from your own loopback MOTIS instance (`MOTIS_LOCAL_ORIGIN`), using its [v6 plan endpoint](https://github.com/motis-project/motis/blob/v2.11.4/openapi.yaml). Bring a licensed timetable feed. The public [Transitous service](https://transitous.org/api/) restricts automated use; this tool does not send agent traffic there. |
| `statistics` | Bounded flat-CSV sample for a GENESIS table and year. Bring your own read-only `GENESIS_TOKEN`; see the [official Destatis API examples](https://github.com/StatistischesBundesamt/GENESIS-Online). Retain Destatis attribution and the table's reuse notices. |
| `jobs_search` | Creates an official Bundesagentur für Arbeit job-search **link**, not a listings API. The [BA terms](https://www.arbeitsagentur.de/nutzungsbedingungen) describe agreements for redistribution. No scraping, borrowed app keys or applicant data. |

## Quickstart

With Git and [uv](https://docs.astral.sh/uv/):

```sh
git clone https://github.com/bhav1212/mcp-germany.git
cd mcp-germany
uv run --locked mcp-germany inspect
uv run --locked mcp-germany inspect --live
```

The first command launches a local stdio server, connects a real MCP client, discovers its tools and requests an official Jobsuche link without network access. The second calls OpenHolidays. To serve a client, use `uv run --locked mcp-germany` without `inspect`.

## Find a DWD warning-region ID

The `warnings` tool takes a DWD **WarncellID**, not a postcode, place name or
five-digit observation-station code. Use the DWD's
[CAP-DWD profile, section 3.6](https://www.dwd.de/DE/leistungen/opendata/help/warnungen/cap_dwd_profile_en_pdf_2_1_14.pdf?__blob=publicationFile&v=2)
to identify the warning-area type and its official municipality key. Its table
lists `109187000` for Kreis Rosenheim, for example. Keep the ID as a string;
different area types can refer to different geographical coverage.

In an MCP client connected using the quickstart configuration, call `warnings`
with these arguments:

```json
{"region": "109187000"}
```

Read the response's `source`, `feed_time_ms`, `region` and `data` fields together:

- `data: []` means the fetched feed has no entries for that ID. It does not
  establish that the ID exists or that the area is safe; the tool does not
  validate IDs against an area catalogue.
- A malformed ID such as `Rosenheim` raises `Use a numeric DWD warning region ID.`
  before any request. The current parser accepts 8 or 9 digits; passing that
  shape check alone does not establish a real warning area.
- A request failure or `DWD warning response changed format.` is an error, not
  an empty warning list. Recheck the source and feed timestamp before use.

This feed is not an emergency-alerting service.

## Configuration

Use the [Claude Desktop / generic stdio configuration](examples/claude-desktop.json), replacing the directory with your absolute checkout path (and `uv` with its absolute path if needed). Put optional provider credentials in your local `.env`, never the example file. Keep the program in stdio mode. No LLM, HTTP listener or externally hosted MCP service is needed. DB and Destatis adapters have contract tests, not a claim of verification against someone's private subscription.

## Architecture

```mermaid
flowchart LR
  Client[MCP client] -->|stdio| Tools[Typed read-only tools]
  Tools --> Public[DWD / OpenHolidays]
  Tools -->|own credentials| Registered[DB / Destatis]
  Tools -->|configured| Local[MOTIS]
  Tools --> Link[Human Jobsuche link]
```

## Roadmap

Approved BA partner integration if usage rights are secured, station discovery, richer delay information and regional warning lookup. An empty alert result is not an all-clear.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Use fixtures in CI, document provenance, and never record authentication headers.

## License

[Apache-2.0](LICENSE) for code. Data licenses are listed above.
