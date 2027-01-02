# Home Assistant Integration

Kamerplanter integrates with Home Assistant via a **Custom Integration**. All plant data, tank values, tasks, and calendar entries appear as native HA entities and can be used in dashboards, automations, and notifications.

## Overview

<!-- diagram-source: user-described — Kamerplanter backend feeds the HA custom integration, which drives dashboards, automations, and notifications -->
```mermaid
flowchart LR
    KP["Kamerplanter<br/>Backend"] -->|REST API<br/>Polling| HA["Home Assistant<br/>Custom Integration"]
    HA --> D["Dashboard<br/>Lovelace Cards"]
    HA --> A["Automations<br/>Blueprints"]
    HA --> N["Notifications<br/>Mobile Push"]
```

| Aspect | Details |
|--------|---------|
| **Repository** | `kamerplanter-ha` (standalone GitHub repo) |
| **Installation** | HACS (Home Assistant Community Store, the standard HA add-on marketplace) or manual |
| **Communication** | REST API polling against Kamerplanter backend |
| **Authentication** | API key (`kp_` prefix) or Light mode (no auth) |
| **Minimum HA version** | Home Assistant Core 2024.1+ |

!!! info "Separate repository"
    The HA integration is **not** part of the Kamerplanter backend. It is developed and installed as a standalone HACS repository.

---

## Installation

### Via HACS (Home Assistant Community Store — recommended)

1. Open **HACS** in Home Assistant
2. Click **Integrations** > **Custom Repositories**
3. Add the repository `kamerplanter/kamerplanter-ha`
4. Search for **Kamerplanter** and click **Install**
5. Restart Home Assistant

### Manual Installation

1. Download the latest release from GitHub
2. Copy `custom_components/kamerplanter/` to your HA `config/custom_components/` directory
3. Restart Home Assistant

---

## Prerequisites: Bidirectional API Access

For a full integration, **both systems need mutual API access**. This requires a token exchange:

<!-- diagram-source: user-described — bidirectional token exchange: Kamerplanter holds an HA access token, HA holds a Kamerplanter API key -->
```mermaid
flowchart LR
    KP["Kamerplanter"] -- "HA Long-Lived<br/>Access Token" --> HA["Home Assistant"]
    HA -- "Kamerplanter<br/>API Key (kp_...)" --> KP
```

| Direction | Token | Purpose | Where to create |
|-----------|-------|---------|----------------|
| **HA → Kamerplanter** | Kamerplanter API key (`kp_` prefix) | HA reads plant data, tank values, tasks | Kamerplanter: **Settings** > **Security & access** > **API keys** |
| **Kamerplanter → HA** | HA Long-Lived Access Token | Kamerplanter reads sensor data, controls actuators <!-- REQ-005, REQ-018 --> | Home Assistant: **Profile** > **Long-Lived Access Tokens** |

!!! warning "Both tokens required"
    Without the **Kamerplanter API key**, the HA integration cannot query data. Without the **HA Access Token**, Kamerplanter cannot read sensor data from Home Assistant or control actuators. For read-only use (HA dashboard only), the Kamerplanter API key alone is sufficient.

### Setting Up Tokens

**1. Create Kamerplanter API key** (for HA → Kamerplanter):

1. In Kamerplanter: **Settings** > **Security & access** > **API keys** > **Create API key**
2. Copy the generated key (`kp_...`)
3. In Home Assistant: Enter during the Kamerplanter integration config flow

**2. Create HA Access Token** (for Kamerplanter → HA):

1. In Home Assistant: **Profile** (bottom left) > **Long-Lived Access Tokens** > **Create Token**
2. Copy the token
3. In Kamerplanter (as operator): **Settings** > **Installation** > **Home Assistant connection** > enter URL and token (the section appears once smart home is switched on under **Integrations**)
    - Or via environment variables: `HA_URL` and `HA_ACCESS_TOKEN`

---

## Auto-Discovery via mDNS (recommended)

With multicast DNS (mDNS) announcement enabled, Home Assistant automatically detects the Kamerplanter backend on the local network — no manual URL entry required. The config flow starts directly at the authentication step.

<!-- diagram-source: user-described — mDNS advertisement lets HA discover the backend and pre-fill the config flow URL, leaving only the API key -->
```mermaid
flowchart LR
    KP["Avahi on the host<br/>or Kamerplanter backend"]
    KP -->|_kamerplanter._tcp.local.| HA["Home Assistant"]
    HA --> D["Discovery notification<br/>Configure"]
    D --> CF["Config flow<br/>URL pre-filled<br/>API key only"]
```

### Requirements

- Backend and Home Assistant run on the **same L2 network** (multicast UDP 5353 reachable).
- Something announces Kamerplanter on the LAN: Avahi on the host (recommended) or the backend itself.

### Enabling through Avahi (recommended)

The Avahi service of the Linux machine through which you reach Kamerplanter on the LAN makes the announcement. It names the port of the user interface or of your reverse proxy, not that of the backend. Home Assistant then talks to Kamerplanter the same way your browser does, and port 8000 does not have to be open on the LAN. `MDNS_ENABLED` stays `false`.

Create a file on that machine; Avahi picks it up without a restart:

```xml title="/etc/avahi/services/kamerplanter.service"
<?xml version="1.0" standalone="no"?>
<!DOCTYPE service-group SYSTEM "avahi-service.dtd">
<service-group>
  <name>Kamerplanter</name>
  <service protocol="ipv4">
    <type>_kamerplanter._tcp</type>
    <port>8080</port>
    <txt-record>instance_id=kp-homelab-01</txt-record>
    <txt-record>mode=light</txt-record>
    <txt-record>api_path=/api</txt-record>
  </service>
</service-group>
```

- **`port`:** the port you open Kamerplanter with on the LAN: `8080` with Docker Compose, `443` behind a reverse proxy or ingress with HTTPS. Home Assistant suggests an `https` address for `443`, otherwise `http`.
- **`instance_id`:** your choice, but unique on the network and unchanged afterwards. Home Assistant recognises the server by it.
- **`mode`:** `light` or `full`, matching `KAMERPLANTER_MODE`. Home Assistant asks for the API key only with `full`.

With Docker Compose you open port 8080 with `KAMERPLANTER_BIND_ADDRESS`, see [step 1 below](#step-1-kamerplanter-url). Port 8000 stays closed; Home Assistant does not need it.

### Enabling in the backend (only without Avahi)

With `MDNS_ENABLED=true` the backend announces itself, with the address of the machine and port 8000. This only works when it runs directly on the LAN without a container or pod network of its own (bare metal). You do not need to set an `INSTANCE_ID`: the backend generates it once and stores it in the database. A value you set yourself takes precedence.

If the nginx of the user interface, or another proxy that passes `/api` on over HTTP, runs on the same machine, set `MDNS_PORT` to its port, e.g. `MDNS_PORT=8080`. Home Assistant then goes through the proxy, and port 8000 can stay blocked for other devices.

!!! danger "A backend that is reachable directly can be deceived about the sender address"
    Normally the nginx in front of the backend writes the caller's real address into `X-Forwarded-For`. A device that reaches port 8000 directly sets this header itself and can give itself any address. That bypasses the rate limits, the device pairing lockout and the IP allowlist of API keys.

    **No value of `TRUSTED_PROXY_HOPS` prevents this.** Leave the variable at the value that matches your proxy chain and block the port instead: in the machine's firewall, allow port 8000 only for the frontend or the proxy. If the backend announces port 8000, the Home Assistant machine needs it too; you then have to trust that machine.

!!! danger "Host network for containers and pods: not recommended, not tested"
    The network mode `host` (Docker Compose) or `hostNetwork: true` (Kubernetes) brings the announcement to the LAN, but also opens port 8000 on all network interfaces of the machine. The warning above applies; do not use it without a firewall rule.

    - **Kubernetes:** NetworkPolicies generally do not apply to a pod on the host network. The chart's rule that admits only the frontend to the backend is then gone. Conversely, the rules of the other pods no longer recognise the backend by its labels: with the policies we ship, the paths frontend → backend and backend → ArangoDB, Valkey and other services are very likely blocked. You would need rules of your own there with the address of the node (`ipBlock`).
    - **Docker Compose:** `KAMERPLANTER_BACKEND_BIND_ADDRESS` has no effect there: port 8000 is open whatever you set. The backend no longer resolves the names of the other services (`ARANGODB_HOST`, `REDIS_URL`), and the frontend no longer finds it as `backend`.

!!! warning "mDNS compatibility by deployment"
    mDNS only works on the local network (multicast). Standard Kubernetes clusters and cloud deployments drop the announcements via overlay networks or lack of a LAN altogether. See the decision matrix: [Environment Variables — mDNS/Zeroconf](../reference/environment-variables.md#mdns-zeroconf-discovery).

### Flow

1. As soon as the announcement is running, Home Assistant shows a "Kamerplanter discovered" notification under **Settings** > **Devices & Services**.
2. Clicking **Configure** opens the config flow with a **pre-filled URL**. It suggests the address and port from the announcement. If you reach Kamerplanter under a name, for example because of the HTTPS certificate, enter your public URL here. When the backend announces itself it names that URL as `external_url`, but the integration does not evaluate the record yet.
3. Only the authentication step remains — enter the API key (`kp_...`) and finish.

If the discovery notification does not appear, use the manual setup wizard below.

---

## Setup (manual)

When auto-discovery is not available (cloud, segmented networks, no machine on the LAN to make the announcement), a 4-step wizard guides you through configuration:

### Step 1: Kamerplanter URL

Enter the URL of your Kamerplanter instance:

- Local: `http://raspberry:8080` or `http://192.168.1.50:8080`
- External: `https://kamerplanter.example.com`

It is the address you open in your browser. The form still suggests `http://localhost:8000`; replace the suggestion. The integration automatically checks reachability via `/api/health`.

!!! note "Kamerplanter on Docker Compose"
    Docker Compose binds port 8080 to `127.0.0.1` by default, so a Home Assistant on another machine cannot reach it. Set `KAMERPLANTER_BIND_ADDRESS=0.0.0.0` in the Kamerplanter server's `.env` and restart the services. The Compose stack runs in Light mode without a login, so this opens your data to every device on the network, not only to Home Assistant — see [Permanent operation — Accessing from other devices](../deployment/docker-dauerbetrieb.md#accessing-from-other-devices).

!!! warning "Entered `http://…:8000` before?"
    Since the two ports were separated, `KAMERPLANTER_BIND_ADDRESS` no longer opens port 8000. After the update Home Assistant then reports that it cannot reach Kamerplanter. Open the Kamerplanter entry under **Settings** > **Devices & Services**, choose **Reconfigure** and replace `8000` with `8080`. Your entities and automations are kept. <!-- Issue #3425 -->

### Step 2: Authentication

| Mode | Description |
|------|------------|
| **Light mode** | No authentication required <!-- REQ-027 --> |
| **API key** | API key with `kp_` prefix (recommended) |
| **Login** | Username and password as fallback |

### Step 3: Select Tenant

For multi-tenant setups (e.g. community gardens), select the desired tenant from the list. For single users, this step is skipped.

### Step 4: Configure Entities

Choose which plants, locations, and tanks should be created as HA entities. By default, all available entities are created.

---

## Available Entities

The integration automatically creates entities for all selected plants, locations, and tanks.

### Plant Entities

| Entity | Type | Unit | Description |
|--------|------|------|------------|
| `sensor.kp_{plant}_phase` | Sensor | -- | Current growth phase |
| `sensor.kp_{plant}_days_in_phase` | Sensor | days | Days in current phase |
| `sensor.kp_{plant}_vpd_target` | Sensor | kPa | VPD (Vapor Pressure Deficit) target for current phase |
| `sensor.kp_{plant}_ec_target` | Sensor | mS/cm | EC target for current phase |
| `sensor.kp_{plant}_photoperiod` | Sensor | h | Photoperiod (light/dark) |
| `sensor.kp_{plant}_gdd_accumulated` | Sensor | GDD | Accumulated growing degree days |
| `sensor.kp_{plant}_harvest_readiness` | Sensor | % | Harvest readiness |
| `sensor.kp_{plant}_karenz_remaining` | Sensor | days | Remaining safety interval (IPM — Integrated Pest Management) |
| `sensor.kp_{plant}_next_watering` | Sensor | -- | Next watering date |
| `sensor.kp_{plant}_health_score` | Sensor | % | Health score |
| `binary_sensor.kp_{plant}_needs_attention` | Binary Sensor | -- | Plant needs attention |

### Tank Entities

| Entity | Type | Unit | Description |
|--------|------|------|------------|
| `sensor.kp_{tank}_ec` | Sensor | mS/cm | Electrical conductivity |
| `sensor.kp_{tank}_ph` | Sensor | pH | pH value |
| `sensor.kp_{tank}_fill_level` | Sensor | % | Fill level |
| `sensor.kp_{tank}_water_temp` | Sensor | C | Water temperature |
| `sensor.kp_{tank}_solution_age_days` | Sensor | days | Nutrient solution age |
| `binary_sensor.kp_{tank}_alert_active` | Binary Sensor | -- | Tank alert active |

### Location Entities

| Entity | Type | Description |
|--------|------|------------|
| `sensor.kp_{location}_active_plants` | Sensor | Number of active plants |
| `sensor.kp_{location}_vpd_current` | Sensor | Current VPD value |
| `binary_sensor.kp_{location}_frost_warning` | Binary Sensor | Reactive frost warning — `on` when the location's current air temperature drops to/below the threshold (see note below) |

!!! note "Reactive, not predictive"
    This entity is populated **reactively**: if the location has a sensor with metric `temperature_celsius` (or, as a fallback, `water_temp_celsius`) linked through Home Assistant (see [Setting Up Tokens](#setting-up-tokens) above), Kamerplanter reports `on` once the latest measured air temperature drops to/below the threshold — default **3 °C**, configurable for self-hosters via the `FROST_WARNING_THRESHOLD_CELSIUS` environment variable — and `off` otherwise. If the location has no air-temperature source, the entity honestly reports `unknown` instead of a fabricated "no frost". The HA coordinator polls the backend endpoint `GET /api/v1/t/{tenant_slug}/locations/{key}/frost-warning` per location for this. <!-- REQ-005, REQ-018, REQ-039 -->

    If several thermometers hang in one location, the **coldest** of them decides. That is the point of a second thermometer at the other end of the tent: a warning that reported the warm end would be silent exactly where the frost is. <!-- Issue #977 -->

    What this entity is **not**: a predictive weather forecast. It only evaluates the *current* reading — a frost warning based on an actual weather forecast (DWD, OpenWeatherMap, Open-Meteo) remains planned but not yet implemented — see [Sensors: Outdoor Sensors](../user-guide/sensors.md#outdoor-sensors-setting-up-a-weather-api).

### Calendar & Tasks

| Entity | Type | Description |
|--------|------|------------|
| `calendar.kp_tasks` | Calendar | All Kamerplanter events (iCal feed) |
| `todo.kp_{location}_tasks` | Todo | Pending tasks per location |

---

## Selecting Published Entities

By default, **no** element is transmitted to Home Assistant. A plant, tank, or location only appears as a HA entity once it is explicitly enabled in Kamerplanter. This **opt-in principle** prevents every record in a garden from automatically appearing in Home Assistant.

!!! note "Prerequisite: Enable Smart Home features"
    The "Publish as Home Assistant sensor" toggle is only visible when the Smart Home integration is enabled for your account. Enable it under **Settings** > **Integrations** > **Smart Home** > turn on HA Integration.

### Toggle on the Detail Page

Open the detail page of the desired plant, tank, or location. In the **Smart Home** section you will find the toggle **"Publish as Home Assistant sensor"**.

| Element | Where to find it |
|---------|-----------------|
| Plant | Plant detail page > "Smart Home" section |
| Tank | Tank detail page > "Smart Home" section |
| Location | Location detail page > "Smart Home" section |

- Toggle **on** — The element is transmitted to Home Assistant; the corresponding entities are created on the next coordinator update.
- Toggle **off** (default) — The element is not transmitted; any previously created entities are removed from Home Assistant.

!!! tip "Publish selectively"
    Only enable the plants and tanks you actively use in automations or dashboards. Fewer entities mean lower polling load and a cleaner HA interface.

### Central Management Tab

To manage multiple elements at once, use the dedicated central section: **Settings → Integrations → "HA publishing"**.

!!! note "Prerequisite: Enable Smart Home features"
    The **"HA publishing"** section only appears when the Smart Home integration is enabled for your account. Enable it under **Settings** > **Integrations** > **Smart Home** > turn on HA Integration.

The tab is divided into three sections — one each for plants, tanks, and locations. Each section lists all existing elements of the current tenant in a tabular view. Individual elements can be enabled or disabled directly with a toggle, without having to open the respective detail page.

| Section | Content |
|---------|---------|
| **Plants** | All plants of the current tenant with publish toggle |
| **Tanks** | All tanks of the current tenant with publish toggle |
| **Locations** | All locations of the current tenant with publish toggle |

!!! tip "Recommended method for initial setup and bulk changes"
    Use the **Settings → Integrations → "HA publishing"** section to quickly configure your selection during first-time setup or after adding multiple new elements. The toggle on the individual detail page remains available as a quick alternative for single elements.

### Tenant Scope

The selection is per tenant (garden). In a community garden with multiple tenants, the publish setting is separate for each tenant — the same user can publish a tank in tenant A but not in tenant B.

### Technical Background (for HA integration developers)

The Kamerplanter backend exposes the enabled keys per entity type via a tenant-scoped endpoint. The `kamerplanter-ha` custom integration should consider only these keys when building entities.

**Retrieve enabled keys:**

```
GET /api/v1/t/{tenant_slug}/ha-publish/enabled-keys/{entity_type}
```

`entity_type` is one of: `plant`, `tank`, `location`

Example response for `entity_type=plant`:

```json
{
  "entity_type": "plant",
  "entity_keys": ["345249", "a1b2c3", "f9e8d7"]
}
```

!!! warning "Field name is `entity_keys`, not `enabled_keys`"
    The response carries the key list in the field **`entity_keys`**. An earlier version of this doc incorrectly named the field `enabled_keys` — integration code expecting that name will not find the field.

**Read or set individual status:**

```
GET  /api/v1/t/{tenant_slug}/ha-publish/{entity_type}/{entity_key}
PUT  /api/v1/t/{tenant_slug}/ha-publish/{entity_type}/{entity_key}
```

PUT body:

```json
{ "enabled": true }
```

**Set several entities at once (bulk update):**

```
PUT /api/v1/t/{tenant_slug}/ha-publish
```

Body (one `entity_type` per call, any number of entries):

```json
{
  "entity_type": "plant",
  "entries": [
    { "entity_key": "345249", "enabled": true },
    { "entity_key": "a1b2c3", "enabled": false }
  ]
}
```

The response is a list of the updated individual statuses (same shape as the individual status endpoint). This is the endpoint the central **"HA Publishing"** management tab in the frontend uses for bulk changes.

!!! warning "Remove deselected entities"
    When an element is deselected (PUT `enabled: false`), the HA integration should actively remove the corresponding entities from Home Assistant (delete entity registry entry). Otherwise stale "unavailable" entities remain in the system.

### Reading live sensor values (for HA integration developers)

The live query returns the current states of every Home Assistant sensor of a location, a site or a tank:

```
GET /api/v1/t/{tenant_slug}/locations/{key}/sensors/live
GET /api/v1/t/{tenant_slug}/sites/{key}/sensors/live
GET /api/v1/t/{tenant_slug}/tanks/{key}/states/live
```

The response carries **two** maps:

| Field | Key | Content |
|------|-----------|--------|
| `readings` | sensor key | The complete answer — one entry per sensor that answered |
| `values` | metric type | A derived single-value view; the freshest reading per metric, plus `sensor_count` and `superseded_sensor_keys` |

The full field lists and the selection rule of the single-value view are in the [API reference](../reference/api-reference.md#live-sensor-readings-of-a-location-site-or-tank).

!!! info "What an existing installation has to do: nothing"
    `values` keeps its key and its field names, so an integration reading only that map keeps working unchanged. What is new is that it now says honestly when it is holding something back: if `sensor_count` is greater than `1`, more than one sensor answered that metric, and `readings` contains all of them. To create both thermometers of a tent as separate entities, read `readings`. <!-- Issue #977 -->

---

## Polling Intervals

The integration uses multiple coordinators with different polling intervals:

| Data Type | Default Interval | Minimum |
|-----------|-----------------|---------|
| Plants | 5 minutes | 2 minutes |
| Locations | 5 minutes | 2 minutes |
| Tanks | 2 minutes | 1 minute |
| Alerts | 1 minute | 30 seconds |
| Tasks | 5 minutes | 2 minutes |

Intervals can be adjusted in the integration options.

---

## Automation Examples

### Phase Change: Switch Light Schedule

When Kamerplanter reports a phase change to "flowering", the light schedule is automatically switched to 12h/12h:

```yaml
alias: "KP: Flowering Start - 12/12 Light"
trigger:
  - platform: state
    entity_id: sensor.kp_northern_lights_phase
    to: "flowering"
action:
  - service: automation.turn_off
    target:
      entity_id: automation.light_18_6_veg
  - service: automation.turn_on
    target:
      entity_id: automation.light_12_12_bloom
  - service: notify.mobile_app_phone
    data:
      title: "Kamerplanter: Flowering started"
      message: "Northern Lights entering flowering. Light switched to 12/12."
```

### VPD Control with Kamerplanter Target

Kamerplanter provides the optimal VPD target per phase. Home Assistant controls the humidifier:

```yaml
alias: "KP: VPD Control"
trigger:
  - platform: template
    value_template: >
      {{ states('sensor.growzelt_vpd') | float(0) >
         (states('sensor.kp_northern_lights_vpd_target') | float(1.0) + 0.2) }}
    id: vpd_too_high
  - platform: template
    value_template: >
      {{ states('sensor.growzelt_vpd') | float(0) <
         (states('sensor.kp_northern_lights_vpd_target') | float(1.0) - 0.1) }}
    id: vpd_ok
action:
  - choose:
      - conditions:
          - condition: trigger
            id: vpd_too_high
        sequence:
          - service: switch.turn_on
            target:
              entity_id: switch.humidifier_tent_1
      - conditions:
          - condition: trigger
            id: vpd_ok
        sequence:
          - service: switch.turn_off
            target:
              entity_id: switch.humidifier_tent_1
```

### Low Tank: Refill Reminder

```yaml
alias: "KP: Tank refill"
trigger:
  - platform: numeric_state
    entity_id: sensor.kp_main_tank_fill_level
    below: 20
action:
  - service: notify.mobile_app_phone
    data:
      title: "Tank almost empty!"
      message: >
        Fill level: {{ states('sensor.kp_main_tank_fill_level') }}%.
        EC: {{ states('sensor.kp_main_tank_ec') }} mS/cm,
        pH: {{ states('sensor.kp_main_tank_ph') }}
```

### Frost Warning: Greenhouse Heating

Requires an air-temperature sensor linked via Home Assistant at the "Greenhouse" location (see the `frost_warning` entity note above).

```yaml
alias: "KP: Frost warning - heating on"
trigger:
  - platform: state
    entity_id: binary_sensor.kp_greenhouse_frost_warning
    to: "on"
action:
  - service: switch.turn_on
    target:
      entity_id: switch.greenhouse_heating
  - service: climate.set_temperature
    target:
      entity_id: climate.greenhouse
    data:
      temperature: 5
  - service: notify.mobile_app_phone
    data:
      title: "Frost warning!"
      message: "Heating activated (frost protection 5 degrees C)."
```

### Care Summary {#care-summary}

If at least two plants are due in the morning, Kamerplanter fires a single `kamerplanter_care_summary` event instead of one `kamerplanter_notification` per reminder. If only one plant is due, or **Batching** is off in your notification settings, it stays with `kamerplanter_notification`. An automation that should react to every care reminder therefore needs both triggers.

The example names every plant that needs water today:

```yaml
alias: "KP: Water today"
trigger:
  - platform: event
    event_type: kamerplanter_care_summary
action:
  - service: notify.mobile_app_phone
    data:
      title: "{{ trigger.event.data.title }}"
      message: >
        {% for r in trigger.event.data.data.reminders if r.reminder_type == 'watering' %}
        {{ r.plant_name }}{{ ", " if not loop.last }}
        {% endfor %}
```

Under `trigger.event.data.data` you find:

| Field | Content |
|-------|---------|
| `count`, `plant_count` | Number of reminders and of plants |
| `plant_keys`, `notification_keys` | Keys of all plants and all notifications |
| `reminders` | Per reminder `notification_key`, `type`, `plant_key`, `plant_name`, `reminder_type`, `task_key`, `due_date`, `urgency` |

With the `notification_key` of an entry you can still confirm the single reminder through the `kamerplanter.confirm_care` action. This only works with the API key of the account the reminder was sent to; with any other key it is not found.

### Confirm Care From the Push {#confirm-care-from-the-push}

If only one plant is due in the morning, or **Batching** is off in your notification settings, the push for care that is due has the button **Done**. The later reminder about overdue care has none. When you tap it, the Companion App fires the event `mobile_app_notification_action` with the action `confirm` in Home Assistant. This automation uses it to confirm exactly that reminder:

```yaml
alias: "KP: Confirm care from the push"
trigger:
  - platform: event
    event_type: mobile_app_notification_action
    event_data:
      action: confirm
variables:
  # iOS
  ios_key: "{{ (trigger.event.data.action_data | default({})).notification_key | default('') }}"
  # Android
  android_key: >-
    {{ trigger.event.data.tag | default('')
       if trigger.event.data.channel | default('') == 'kamerplanter' else '' }}
condition:
  - condition: template
    value_template: "{{ (ios_key or android_key) | string | length > 0 }}"
action:
  - service: kamerplanter.confirm_care
    data:
      notification_key: "{{ ios_key or android_key }}"
```

What the event contains depends on the device:

| Field in the event | iOS | Android |
|--------------------|-----|---------|
| `action_data.notification_key`, `action_data.task_key` | yes | do not use |
| `tag` (key of the notification) | no | yes |
| `channel` (always `kamerplanter`) | no | yes |
| `notification_key`, `task_key` | no | with local delivery only |

The key of the notification is enough, because each one belongs to exactly one task. Other apps use the action `confirm` too. That is why the condition in the example only lets messages through that are marked like those from Kamerplanter.

Confirming only works with the API key of the account the reminder was sent to. That account needs the grower or lead role. If somebody taps a push that went to another account, the care stays open. On Android the push disappears all the same; you only see the error in the trace of the automation.

If you have set up Kamerplanter more than once in Home Assistant, add `entry_id` under `data`. Otherwise the action does not know which entry is meant.

From two due plants on you get the [summary](#care-summary), unless you switched it off. It has no button.

### Harvest Readiness: Push Notification

```yaml
alias: "KP: Harvest almost ready"
trigger:
  - platform: numeric_state
    entity_id: sensor.kp_white_widow_harvest_readiness
    above: 80
condition:
  - condition: template
    value_template: >
      {{ states('sensor.kp_white_widow_karenz_remaining') | int(99) == 0 }}
action:
  - service: notify.mobile_app_phone
    data:
      title: "Harvest ready!"
      message: >
        Readiness: {{ states('sensor.kp_white_widow_harvest_readiness') }}%.
        Safety interval elapsed. Check trichomes!
```

---

## Accessing Phase Attributes via Jinja2 Templates

The `phase_timeline` and `phase` sensors provide structured attributes that can be combined in Jinja2 templates. This allows you to access detailed phase information directly in dashboards or automations.

### Retrieve Current Phase Details

The `phase_timeline` sensor stores each phase as an attribute with status, start date, and duration. The `phase` sensor returns the current phase name — combining both gives you dynamic access:

```yaml
# Days in current phase (dynamic)
{{ state_attr('sensor.kp_345249_phase_timeline',
              states('sensor.kp_345249_phase')).days }}

# Start date of current phase
{{ state_attr('sensor.kp_345249_phase_timeline',
              states('sensor.kp_345249_phase')).started }}

# Status of current phase (current/completed)
{{ state_attr('sensor.kp_345249_phase_timeline',
              states('sensor.kp_345249_phase')).status }}
```

### Query a Specific Phase Directly

```yaml
# When did the vegetative phase start?
{{ state_attr('sensor.kp_345249_phase_timeline', 'vegetative').started }}

# How many days did germination last?
{{ state_attr('sensor.kp_345249_phase_timeline', 'germination').days }}
```

### Progress Attributes

The `phase_timeline` sensor provides additional progress attributes:

```yaml
# Name of the current phase
{{ state_attr('sensor.kp_345249_phase_timeline', 'current_phase_name') }}

# Days in current phase
{{ state_attr('sensor.kp_345249_phase_timeline', 'days_in_phase') }}

# Next planned phase (for planting runs)
{{ states('sensor.kp_345249_next_phase') }}
```

### Example: Markdown Card with Phase Info

```yaml
type: markdown
content: >
  **{{ states('sensor.kp_345249_phase') | title }}** for
  {{ state_attr('sensor.kp_345249_phase_timeline',
                 states('sensor.kp_345249_phase')).days }} days
  (started: {{ state_attr('sensor.kp_345249_phase_timeline',
                           states('sensor.kp_345249_phase')).started }})

  Next phase: **{{ states('sensor.kp_345249_next_phase') | default('--') }}**
```

### Example: Conditional Automation Based on Phase Duration

```yaml
alias: "KP: Flowering reminder after 8 weeks"
trigger:
  - platform: template
    value_template: >
      {{ state_attr('sensor.kp_345249_phase_timeline',
                     states('sensor.kp_345249_phase')).days | int(0) >= 56 }}
condition:
  - condition: state
    entity_id: sensor.kp_345249_phase
    state: "flowering"
action:
  - service: notify.mobile_app_phone
    data:
      title: "8 weeks of flowering reached"
      message: >
        Plant has been flowering for
        {{ state_attr('sensor.kp_345249_phase_timeline', 'flowering').days }}
        days. Check trichomes!
```

!!! tip "General attribute access pattern"
    The pattern `state_attr('sensor.kp_{id}_phase_timeline', states('sensor.kp_{id}_phase'))` works for all Kamerplanter plants and planting runs. For runs, additional attributes like `phase_week`, `phase_progress_pct`, and `remaining_days` are available.

---

## Lovelace Custom Cards

In addition to standard HA cards, the `kamerplanter-ha` repository provides optional **Custom Lovelace Cards**:

- **Tank Card** — Fill level, EC, pH, and water temperature at a glance
- **Phase Timeline Card** — Visual phase progression of a plant
- **Nutrient Mix Card** — Current mix with individual components

Cards are configured via the standard HA editor (entity picker, no YAML required).

---

## Troubleshooting

| Error | Cause | Solution |
|-------|-------|---------|
| "Kamerplanter not reachable" | Backend offline or wrong URL | Check URL, start backend |
| "API key invalid" | Key revoked or incorrect | Generate new API key in Kamerplanter |
| Entity shows "unavailable" | Coordinator update failed | Check logs, increase polling interval |

Diagnostics data is available under **Settings** > **Integrations** > **Kamerplanter** > **Diagnostics**.

---

## See Also

- [Sensors](../user-guide/sensors.md) — Hybrid sensors with HA as data source
- [Calendar](../user-guide/calendar.md) — iCal feed for HA calendar entity
- [Tank Management](../user-guide/tanks.md) — Tank entities in detail
