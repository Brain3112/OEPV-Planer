# OEPV-Planer for Home Assistant

**English** · [Deutsch](README.de.md)

> **Personal project · No support**
>
> This is a personal project published for source code transparency and licensing compliance. No support is provided. Bug reports, feature requests and external contributions are not accepted.

**When does the next train leave, and will I make my connection?** OEPV-Planer is a public transport dashboard for Home Assistant. Check departures in two directions, compare journeys and see which stops a train passes before it reaches your station. A custom integration handles timetable requests. A single JavaScript module provides all dashboard cards.

**0.2.4 · Test release · Manual installation** · [EUPL 1.2](LICENSE) · [Data sources and privacy (German)](docs/Datenquellen.md) · [Development and testing (German)](docs/Entwicklung.md)

> The integration setup is available in English and German. The dashboard cards currently use German labels. This guide includes the labels you’ll see on screen.

## What’s on the dashboard?

| View | What you can do |
| --- | --- |
| Abfahrten · Departures | See up to five departures in each direction, including scheduled and expected times, cancellations and platforms where available. |
| Verbindungen · Connections | Save up to four shared routes. Compare up to two journeys per search, including walking legs, transfers and service notices. |
| Einstellungen · Settings | Choose stations, manage access and favourites, configure IRIS, pause live requests and check diagnostics and API usage. |
| Kompaktkarte · Compact card | Show both directions on another dashboard. Select the card to open a Home Assistant dashboard or an HTTPS link. |

New installations start with an empty departure board and four empty route slots. Under **Einstellungen → Abfahrtsmonitor** (Settings → Departure board), choose a departure station and one station in each direction. All three stations must be different. Select **Speichern** (Save) and open **Abfahrten** (Departures). A train appears under the first of the two stations it calls at, even if it continues beyond it. Updates preserve saved stations.

## Before you start

- You need a Home Assistant administrator account, dashboards managed through the UI and access to the directory containing `configuration.yaml`. The planner uses the `Europe/Berlin` time zone.
- Version 0.2.2 was tested with Home Assistant Core 2026.12.4. Version 0.2.4 was tested locally with simulated services. No minimum Core version has been established. This package supports manual installation only.
- **An empty board makes no timetable requests.** Station searches send your search terms to Transitous and require live requests to be enabled. Once configured, opening the board, bringing the compact card into view or opening saved routes can trigger external requests. To test offline, avoid searching. If settings already exist, use the settings-only card to pause live requests first.
- Follow the [Transitous API policy](https://transitous.org/api/). **Commercial use of the public Transitous service is prohibited.** Coordinate automated requests with Transitous in advance, particularly if your dashboard stays open or reopens automatically. Review the notes on IRIS and bahn.jetzt below before using live data.

## Installation

1. Verify that you have a recent, successful Home Assistant backup and check for existing files. From the extracted archive, copy only `custom_components/oepv_planer/` and `www/oepv-planer-card.js` to the corresponding paths in your Home Assistant configuration directory. Preserve other files in shared directories. Keep private data out of `www`.
2. Check your Home Assistant configuration. If the check passes, restart Home Assistant Core. Home Assistant manages the `defusedxml` dependency declared in the manifest.
3. Go to **Settings → Devices & services → Add integration → OEPV-Planer**. Enter a working contact email address. Every request to Transitous includes it in the HTTP User-Agent header. Use **Reconfigure** to change it later.
4. Go to **Settings → Dashboards → Menu → Resources**. Register `/local/oepv-planer-card.js?v=0.2.4` once as a **JavaScript module**. Enable advanced mode in your profile if needed. Reload your browser.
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
| Administrator · Planner administrator | Also manage the departure board, live requests, IRIS, usage statistics and diagnostics. |
| HA-Administrator · Home Assistant administrator | All features, including role assignment. This role is automatic. |

**Saved routes are shared.** Only save destinations you’re comfortable sharing with authorised users. Revoking access affects subsequent requests. Previously displayed information may remain visible until the page reloads.

## APIs and privacy

| Provider | Purpose | When data is requested |
| --- | --- | --- |
| [Transitous / MOTIS](https://transitous.org/api/) | Place search, journey planning, train stops and departures | When searching, opening a view or refreshing it |
| [DB IRIS](https://iris.noncd.db.de/) | Additional disruption reasons and cancellation information | Optional and off by default. Terms for direct access remain unclear. |
| [bahn.jetzt](https://bahn.jetzt/) | Reported positions of approaching trains | Automatically for eligible journeys. There is no separate switch. |
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | Destination marker on the embedded map | When the map opens in your browser |

Transitous receives your contact email and, depending on the request, search text, station identifiers, coordinates or travel times. With IRIS enabled, the planner can send station names, station numbers and time windows to Deutsche Bahn. The bahn.jetzt request retrieves a general snapshot without your email or route. Your browser sends the map area and destination coordinates directly to OpenStreetMap when you open the map.

[Request details and retention periods (German)](docs/Datenquellen.md) · [Transitous data sources](https://transitous.org/sources/) · © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)

## Frequently asked questions

**Why can’t I see the train’s position?** The planner needs an unambiguous train match and a plausible position on the approach to your boarding station. It must have received the data less than 90 seconds ago. The measurement time may be unknown. A request counted in the statistics does not guarantee a match or a GPS reading. The OpenStreetMap view shows only the destination.

**Why are some departures or platforms missing?** The board requests up to 36 rail departures. Results may be incomplete if the data omits a selected stop or platform. Transfer warnings are estimates. Check important journeys with the operator.

**How do I stop live requests?** Select **Live-Abrufe pausieren** in the planner settings. The pause applies to all devices and survives a restart. Select **Live-Abrufe fortsetzen** to resume. Requests already in progress and external content loaded by your browser are outside this control.

**Unknown card or access denied?** Check the resource type, path and version parameter. Verify that the integration has loaded. Reload your browser and check dashboard visibility and planner permissions separately.

## Updates and removal

Back up Home Assistant before updating. Replace the integration and card together, check the configuration, restart Core and update the version parameter on the existing resource URL. To roll back, restore the previous files and matching resource URL. If the stored data is incompatible, restore the corresponding backup.

To uninstall, remove the cards and dashboard resource first. Remove the integration through Home Assistant while its Python files are still in place. **This deletes planner settings, usage statistics and diagnostics.** Then remove only the planner files and restart Core. Avoid editing `.storage` directly.

## Licence

The project uses the [European Union Public Licence 1.2](LICENSE) (SPDX `EUPL-1.2`). The [official English text](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32017D0863) permits commercial use of the code and includes copyleft obligations. See Articles 3 and 5 in particular when distributing the software or making modified versions available.

The licence grants no rights to third-party services or timetable data. **Commercial applications may not use the public Transitous service configured here.** They would need to use a suitable self-hosted or separately licensed data service. Dependencies retain their own licences.

This independent project is unaffiliated with Home Assistant, Deutsche Bahn and the other providers mentioned above.
