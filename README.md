# OEPV-Planer for Home Assistant

**English** · [Deutsch](README.de.md)

## AI assistance

ChatGPT Codex assisted with development and testing. Google Gemini performed static reviews of 0.2.4 and the 0.3.0 review snapshot. Those reviews did not cover the changes in 0.3.1.

## Support

> **Personal project · No support**
>
> This is a personal project published for source code transparency and licensing compliance. No support is provided. Bug reports, feature requests and external contributions are not accepted.

## Disclaimer

**Use this integration at your own risk.** It is provided “as is” without warranty. Timetables, delays, cancellations and train positions may be incomplete, inaccurate or out of date. Check important journeys directly with the transport operator.

Warranty and liability are governed by Articles 7 and 8 of the [EUPL 1.2](LICENSE). Any liability that cannot be excluded by law remains unaffected.

**When does the next train leave, and will I make my connection?** OEPV-Planer is a public transport dashboard for Home Assistant. Check departures in two directions, compare journeys and see which stops a train passes before it reaches your station. A custom integration handles timetable requests. A single JavaScript module provides all dashboard cards.

**Version 0.3.1** · [Changes (German)](CHANGELOG.md) · [EUPL 1.2](LICENSE) · [Data sources and privacy (German)](docs/Datenquellen.md) · [Development and testing (German)](docs/Entwicklung.md)

> The integration setup is available in English and German. The dashboard cards currently use German labels. This guide includes the labels you’ll see on screen.

## What’s on the dashboard?

| View | What you can do |
| --- | --- |
| Abfahrten · Departures | See up to five departures in each direction, including scheduled and expected times, cancellations and platforms where available. |
| Verbindungen · Connections | Save up to four shared routes. Compare up to two journeys per search, including walking legs, transfers and service notices. |
| Einstellungen · Settings | Choose stations, manage access and favourites, configure IRIS and bahn.jetzt independently, pause live requests and check diagnostics and API usage. |
| Kompaktkarte · Compact card | Show both directions on another dashboard. Select the card to open a Home Assistant dashboard or an HTTPS link. |

New installations start with an empty departure board and four empty route slots. Under **Einstellungen → Abfahrtsmonitor** (Settings → Departure board), choose a departure station and one station in each direction. All three stations must be different. Select **Speichern** (Save) and open **Abfahrten** (Departures). A train appears under the first of the two stations it calls at, even if it continues beyond it. Updates preserve saved stations.

## Before you start

- You need a Home Assistant administrator account. Manual installation also requires access to the configuration directory. The dashboard examples use the Home Assistant UI. The planner uses the `Europe/Berlin` time zone.
- Version 0.3.1 was tested locally with simulated Home Assistant interfaces and transport data. The last live test covered 0.2.5. No minimum Core version has been established. Migration to HACS has not yet been tested on the target system.
- **An empty board makes no timetable requests.** Station searches send your search terms to Transitous and require live requests to be enabled. Once configured, opening the board, bringing the compact card into view or opening saved routes can trigger external requests. To test offline, avoid searching. If settings already exist, use the settings-only card to pause live requests first.
- Follow the [Transitous API policy](https://transitous.org/api/). **Commercial use of the public Transitous service is prohibited.** Coordinate automated requests with Transitous in advance, particularly if your dashboard stays open or reopens automatically. Review the notes on IRIS and bahn.jetzt below before using live data.

## Installation

Already using the planner? Follow [Updates and removal](#updates-and-removal) to keep your existing settings.

1. Verify your backup and choose one installation method.
   - **HACS** · Add `https://github.com/Brain3112/OEPV-Planer` as an **Integration** under [Custom repositories](https://www.hacs.xyz/docs/faq/custom_repositories/). Open OEPV-Planer in HACS, select **Download** once and check that the desired version is available.
   - **Manual** · Copy the entire `custom_components/oepv_planer/` directory, including `www/`, to the same path under your Home Assistant configuration directory. Preserve shared directories.
2. Check your Home Assistant configuration. If the check passes, restart Home Assistant Core. Home Assistant manages the `defusedxml` dependency declared in the manifest.
3. Go to **Settings → Devices & services → Add integration → OEPV-Planer**. Enter a working contact email address. Every request to Transitous includes it in the HTTP User-Agent header. Use **Reconfigure** to change it later.
4. Reload your browser. The integration registers the cards automatically. Do not add a separate dashboard resource.
5. Create an empty dashboard with the URL path `oepv-planer`. Paste [examples/dashboard.yaml](examples/dashboard.yaml) into the raw configuration editor of the **new** dashboard. Avoid overwriting an existing dashboard. The departure board opens first. The option `zentral: true` hides duplicate settings buttons.

For a settings-only first run, add this manual card instead of the full dashboard in step 5. Select **Live-Abrufe pausieren** to pause live requests.

```yaml
type: custom:oepv-planer-card
einstellungen: true
```

### Add the compact card to your main dashboard

Search for **OEPV-Planer – Kompaktkarte** in the card picker. Choose a dashboard or link in the visual editor. The preview uses sample departures. You can also add [the card manually](examples/kompakt.yaml).

```yaml
type: custom:oepv-kompakt
ziel: /oepv-planer/abfahrten
```

If your dashboard has a different URL, adjust the path. For an external destination, use an HTTPS address such as `ziel: "https://example.org/"`. The compact card shares the full departure board’s stations and access rules.

## Manage access

As a Home Assistant administrator, open **Einstellungen → Benutzerverwaltung** in the planner, choose a role and select **Berechtigungen speichern** (Save permissions). Roles apply only to the planner. For other users to see the dashboard, also turn off the dashboard’s **Admin only** setting in Home Assistant.

| Role shown in the UI | Permissions |
| --- | --- |
| Kein Zugriff · No access | No planner data. Default for new regular accounts. |
| Nur Anzeige · View | Request departures and journeys for saved routes. |
| Bearbeiten · Edit | Also search, plan alternatives and change shared routes and favourites. |
| Administrator · Planner administrator | Also manage the departure board, live requests, IRIS, bahn.jetzt, usage statistics and diagnostics. |
| HA-Administrator · Home Assistant administrator | All features, including role assignment. This role is automatic. |

Inactive users cannot access the planner. Revoke their saved grants to prevent automatic access after reactivation. Saving permissions removes grants for deleted accounts. Viewers can choose travel times but cannot force a cache refresh.

**Saved routes are shared.** Only save destinations you’re comfortable sharing with authorised users. Revoking access affects subsequent requests. Previously displayed information may remain visible until the page reloads.

## APIs and privacy

| Provider | Purpose | When data is requested |
| --- | --- | --- |
| [Transitous / MOTIS](https://transitous.org/api/) | Place search, journey planning, train stops and departures | When searching, opening a view or refreshing it |
| [DB IRIS](https://iris.noncd.db.de/) | Additional disruption reasons and cancellation information | Optional and off by default. Terms for direct access remain unclear. |
| [bahn.jetzt](https://bahn.jetzt/) | Reported positions of approaching trains | For eligible journeys after enabling **Einstellungen → bahn.jetzt aktivieren** |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | Destination marker on the embedded map | When the map opens in your browser |

Transitous receives your contact email and, depending on the request, search text, station identifiers, coordinates or travel times. With IRIS enabled, the planner can send station names, station numbers and time windows to Deutsche Bahn. The bahn.jetzt request retrieves a general snapshot without your email or route. Your browser sends a fixed area around the destination and its coordinates directly to OpenStreetMap when you open the map.

[Request details and retention periods (German)](docs/Datenquellen.md) · [Transitous data sources](https://transitous.org/sources/) · © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)

## Frequently asked questions

**What does +0 mean?** The reported departure matches the scheduled time exactly. *Geschätzt* carries forward a delay from an earlier event. *Prognose* is a prediction for this stop and *bestätigt* means an observed time. Schedule-only and stale data do not get a green +0. *Gleis offen* means no platform number is available. *In 5 min* counts down to the displayed departure. Services skipping the direction stop are omitted for that direction. Cancelled trains remain marked as cancelled.

**Why can’t I see the train’s position?** Check that bahn.jetzt is enabled. The planner needs an unambiguous train match and a plausible position on the approach to your boarding station. It must have received the data less than 90 seconds ago. The measurement time may be unknown. A request counted in the statistics does not guarantee a match or a GPS reading. The OpenStreetMap view shows only the destination.

**Why are some departures or platforms missing?** The board requests up to 36 rail departures. Results may be incomplete if the data omits a selected stop or platform. Transfer warnings are estimates. Check important journeys with the operator.

**How do I stop live requests?** Select **Live-Abrufe pausieren** in the planner settings. The pause applies to all devices and survives a restart. Select **Live-Abrufe fortsetzen** to resume. Requests already in progress and external content loaded by your browser are outside this control.

**Unknown card or access denied?** Check that the integration has loaded and no old manual resource remains. Reload your browser and check dashboard visibility and planner permissions separately.

## Diagnostics

Under **Einstellungen → Diagnose** (Settings → Diagnostics), planner and Home Assistant administrators can filter incidents by provider and status (*Offen* for open, *Behoben* for resolved). The planner groups repeated failures and keeps up to 5,000 incidents for 30 days after the last occurrence. Failed requests show the latest attempt’s duration in milliseconds and the HTTP status when available. A timeout may have no status code.

The list shows 50 incidents per page, most recent first. **Treffer exportieren** saves all matching incidents across all pages as JSON. Clear both filters for a full export. Review exports before sharing.

## Updates and removal

Keep the existing Home Assistant entry and dashboards. **Do not remove the integration to update it.** Routes, favourites, board settings, IRIS, pause state, contact details and permissions stay local. Train positions from bahn.jetzt are off by default on new installations and when upgrading from a version without this switch. To enable them, select **Einstellungen → bahn.jetzt aktivieren**. Later updates retain your choice.

**One-time migration from 0.2.5 or earlier**

1. Verify your backup, pause live requests and record the existing resource URL for rollback. Keep the old `www/oepv-planer-card.js` file for now.
2. Update the complete integration folder as described in [Installation](#installation), step 1. To migrate a manual installation to HACS, download the integration once in HACS. Keep the existing HA entry and skip initial setup.
3. Under **Settings → Dashboards → Menu → Resources**, remove only the old `/local/oepv-planer-card.js` entry including any version parameter. For YAML resources, remove the entire resource entry including `url` and `type`. Keep the dashboard cards.
4. Check the configuration, restart Core and reload all open HA pages. Verify the cards, settings and permissions before deleting the old standalone file.

**Subsequent updates** After verifying a backup, use **Settings → Updates** for HACS-managed installations or replace the integration directory manually. Check the configuration, restart Core and reload your browser. The card URL follows the version automatically.

**HACS version selection** · Select the desired GitHub release when available. Without releases HACS can track the default branch, so documentation-only changes may also appear as updates. A Git tag alone does not create a GitHub release. If a duplicate card warning appears in the browser console, check for old resources and reload all tabs.

**Rollback** Restore the previous integration directory. For versions through 0.2.5, restore the separate card file and recorded resource as well. Restart Core and reload your browser. Restore the matching backup if stored data is incompatible.

To uninstall, remove the cards first. Remove the integration through Home Assistant while its Python files are still in place. **This deletes planner settings, usage statistics and diagnostics.** Then remove only the planner files and restart Core. Avoid editing `.storage` directly.

## Licence

The project uses the [European Union Public Licence 1.2](LICENSE) (SPDX `EUPL-1.2`). The [official English text](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32017D0863) permits commercial use of the code and includes copyleft obligations. See Articles 3 and 5 in particular when distributing the software or making modified versions available.

The licence grants no rights to third-party services or timetable data. **Commercial applications may not use the public Transitous service configured here.** They would need to use a suitable self-hosted or separately licensed data service. Dependencies retain their own licences.

This independent project is unaffiliated with Home Assistant, Deutsche Bahn and the other providers mentioned above.
